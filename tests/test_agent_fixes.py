import pytest
import os
import tempfile
from src.core.types import ToolCall, ToolResult, ToolStatus, Message, GuardResult
from src.llm.provider import ChatResponse, LLMProvider, ToolSchema
from src.llm.mock_provider import MockProvider
from src.llm.parser import ActionParser
from src.tools.base import Tool
from src.tools.dispatcher import ToolDispatcher
from src.guardrail.guardrail import Guardrail
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.agent_runner import AgentRunner


class RecordingProvider(LLMProvider):
    def __init__(self, responses):
        self._responses = responses
        self._index = 0
        self.received_messages = []

    def chat(self, messages, tools):
        self.received_messages.append([Message(role=m.role, content=m.content) for m in messages])
        if self._index >= len(self._responses):
            return ChatResponse(content="")
        r = self._responses[self._index]
        self._index += 1
        return r

    def tool_schema(self):
        return []


class EchoTool(Tool):
    @property
    def name(self): return "echo"

    @property
    def description(self): return "Echo back"

    @property
    def parameters(self): return {"type": "object", "properties": {"msg": {"type": "string"}}}

    def execute(self, params):
        return ToolResult(status=ToolStatus.SUCCESS, data=f"echo: {params.get('msg', '')}")


def _make_runner(responses, guardrail=None):
    session = SessionMemory()
    tmpdir = tempfile.mkdtemp()
    dispatcher = ToolDispatcher()
    dispatcher.register(EchoTool())
    return AgentRunner(
        provider=RecordingProvider(responses),
        dispatcher=dispatcher,
        guardrail=guardrail or Guardrail(workspace=tmpdir, blacklist=[], confirm_list=[]),
        feedback_loop=FeedbackLoop(max_retries=3),
        context_builder=ContextBuilder(session, ProjectMemory(os.path.join(tmpdir, "m.json"))),
        session_memory=session,
        max_iterations=10,
    )


class TestToolResultFeedback:
    """Bug #2/#5: 工具成功后结果必须回灌给 LLM"""

    def test_tool_result_in_context_after_continue(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"msg": "hello"})]),
            ChatResponse(content="done"),
        ]
        runner = _make_runner(responses)
        runner.run("test")

        provider = runner._provider
        assert len(provider.received_messages) == 2
        second_call_messages = provider.received_messages[1]
        contents = [m.content for m in second_call_messages]
        assert any("echo" in c and "hello" in c for c in contents), \
            "第二次 LLM 调用必须包含工具结果"

    def test_continue_does_not_repeat_same_tool(self):
        """工具成功后 LLM 不应重复调用同一工具"""
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"msg": "a"})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"msg": "b"})]),
            ChatResponse(content="finished"),
        ]
        runner = _make_runner(responses)
        result = runner.run("test")
        assert "finished" in result


class TestCtrlCInterrupt:
    """Bug #1: Ctrl+C 应中断并返回，不崩溃"""

    def test_keyboard_interrupt_returns_gracefully(self):
        class InterruptProvider(RecordingProvider):
            def chat(self, messages, tools):
                self.received_messages.append(messages)
                if self._index == 1:
                    raise KeyboardInterrupt
                return super().chat(messages, tools)

        session = SessionMemory()
        tmpdir = tempfile.mkdtemp()
        dispatcher = ToolDispatcher()
        dispatcher.register(EchoTool())
        runner = AgentRunner(
            provider=InterruptProvider([
                ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"msg": "x"})]),
                ChatResponse(content="never"),
            ]),
            dispatcher=dispatcher,
            guardrail=Guardrail(workspace=tmpdir, blacklist=[], confirm_list=[]),
            feedback_loop=FeedbackLoop(max_retries=3),
            context_builder=ContextBuilder(session, ProjectMemory(os.path.join(tmpdir, "m.json"))),
            session_memory=session,
            max_iterations=10,
        )
        try:
            result = runner.run("test")
            assert "中断" in result or "interrupt" in result.lower()
        except KeyboardInterrupt:
            pytest.fail("KeyboardInterrupt should be caught by agent, not propagated")


class TestHITLConfirmation:
    """Bug #3/#4: NEED_CONFIRM 和 BLOCK 应提示用户确认，不直接终止"""

    def test_need_confirm_calls_on_confirm(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="shell", args={"command": "git push"})]),
        ]
        confirm_results = []

        def on_confirm(message):
            confirm_results.append(message)
            return True

        runner = _make_runner(
            responses,
            guardrail=Guardrail(workspace=tempfile.mkdtemp(), blacklist=[], confirm_list=["git push"]),
        )
        result = runner.run("push", on_confirm=on_confirm)
        assert len(confirm_results) == 1
        assert "git push" in confirm_results[0]

    def test_block_calls_on_confirm(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="shell", args={"command": "rm -rf /"})]),
        ]
        confirm_results = []

        def on_confirm(message):
            confirm_results.append(message)
            return False

        runner = _make_runner(
            responses,
            guardrail=Guardrail(workspace=tempfile.mkdtemp(), blacklist=["rm -rf"], confirm_list=[]),
        )
        result = runner.run("delete", on_confirm=on_confirm)
        assert len(confirm_results) == 1
        assert "rm -rf" in confirm_results[0] or "block" in confirm_results[0].lower()

    def test_block_user_confirms_continues(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="shell", args={"command": "rm -rf /"})]),
            ChatResponse(content="ok done"),
        ]
        runner = _make_runner(
            responses,
            guardrail=Guardrail(workspace=tempfile.mkdtemp(), blacklist=["rm -rf"], confirm_list=[]),
        )
        result = runner.run("delete", on_confirm=lambda msg: True)
        assert "ok done" in result

    def test_block_user_rejects_stops(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="shell", args={"command": "rm -rf /"})]),
        ]
        runner = _make_runner(
            responses,
            guardrail=Guardrail(workspace=tempfile.mkdtemp(), blacklist=["rm -rf"], confirm_list=[]),
        )
        result = runner.run("delete", on_confirm=lambda msg: False)
        assert "取消" in result or "reject" in result.lower() or "stop" in result.lower()


class TestStopFlag:
    """Bug #6: /stop 应能中断运行中的 agent"""

    def test_stop_flag_interrupts_loop(self):
        responses = [ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"msg": str(i)})]) for i in range(20)]
        runner = _make_runner(responses)

        def on_progress(msg):
            if runner._provider._index >= 3:
                runner.stop()

        runner.run("loop", on_progress=on_progress)
        assert runner._provider._index < 10