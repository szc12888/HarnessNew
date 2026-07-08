from src.core.types import ToolCall, ToolResult, ToolStatus, RetryAction
from src.llm.provider import ChatResponse
from src.llm.mock_provider import MockProvider
from src.tools.base import Tool
from src.tools.dispatcher import ToolDispatcher
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.guardrail.guardrail import Guardrail
from src.agent_runner import AgentRunner
import tempfile
import os


class EchoTool(Tool):
    @property
    def name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "Echoes back the input"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {"message": {"type": "string"}}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.SUCCESS, data=params.get("message", ""))


class TestAgentRunner:
    def setup_method(self):
        self.session = SessionMemory()
        self.tmpdir = tempfile.mkdtemp()
        self.project = ProjectMemory(os.path.join(self.tmpdir, "memory.json"))
        self.dispatcher = ToolDispatcher()
        self.dispatcher.register(EchoTool())
        self.guardrail = Guardrail(workspace=self.tmpdir, blacklist=[], confirm_list=[])
        self.feedback_loop = FeedbackLoop(max_retries=3)
        self.context_builder = ContextBuilder(self.session, self.project)

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_runner_returns_text_response(self):
        responses = [ChatResponse(content="Hello, I am your assistant")]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=5,
        )
        result = runner.run("hi")
        assert result == "Hello, I am your assistant"

    def test_runner_executes_tool_and_continues(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "pong"})]),
            ChatResponse(content="Done"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=5,
        )
        result = runner.run("ping")
        assert result == "Done"

    def test_runner_stores_history(self):
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "ok"})]),
            ChatResponse(content="Done"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=5,
        )
        runner.run("do it")
        history = self.session.load("history")
        assert history is not None
        assert len(history) >= 2

    def test_runner_hits_max_iterations(self):
        responses = []
        for i in range(10):
            responses.append(ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": str(i)})]))
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=3,
        )
        result = runner.run("loop")
        assert "停止" in result or "迭代" in result or "max" in result.lower()

    def test_runner_guardrail_blocks(self):
        responses = [ChatResponse(content="", tool_calls=[ToolCall(name="shell", args={"command": "rm -rf /"})])]
        provider = MockProvider(responses)
        strict_guardrail = Guardrail(workspace=self.tmpdir, blacklist=["rm -rf"], confirm_list=[])
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=strict_guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=5,
        )
        result = runner.run("delete all")
        assert "拦截" in result or "guard" in result.lower() or "block" in result.lower()

    def test_runner_guardrail_needs_confirm(self):
        responses = [ChatResponse(content="", tool_calls=[ToolCall(name="shell", args={"command": "git push"})])]
        provider = MockProvider(responses)
        confirm_guardrail = Guardrail(workspace=self.tmpdir, blacklist=[], confirm_list=["git push"])
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=confirm_guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=5,
        )
        result = runner.run("push")
        assert "确认" in result or "confirm" in result.lower()


class FailingEchoTool(Tool):
    @property
    def name(self) -> str:
        return "failing_echo"

    @property
    def description(self) -> str:
        return "Always fails"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.ERROR, error="intentional failure")


class TestAgentRunnerRetry:
    def setup_method(self):
        self.session = SessionMemory()
        self.tmpdir = tempfile.mkdtemp()
        self.project = ProjectMemory(os.path.join(self.tmpdir, "memory.json"))
        self.guardrail = Guardrail(workspace=self.tmpdir, blacklist=[], confirm_list=[])
        self.context_builder = ContextBuilder(self.session, self.project)

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_runner_retry_on_failure(self):
        fail_dispatcher = ToolDispatcher()
        fail_dispatcher.register(FailingEchoTool())
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]),
            ChatResponse(content="I give up"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=fail_dispatcher,
            guardrail=self.guardrail,
            feedback_loop=FeedbackLoop(max_retries=3),
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("do it")
        assert "give up" in result.lower() or "human" in result.lower() or "人工" in result or "Need" in result.lower()

    def test_runner_hitl_on_exceeded_retries(self):
        fail_dispatcher = ToolDispatcher()
        fail_dispatcher.register(FailingEchoTool())
        responses = []
        for i in range(5):
            responses.append(ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]))
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=fail_dispatcher,
            guardrail=self.guardrail,
            feedback_loop=FeedbackLoop(max_retries=2),
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("do it")
        assert "human" in result.lower() or "人工" in result or "give up" in result.lower()

    def test_runner_empty_tool_name_stops_after_3(self):
        dispatcher = ToolDispatcher()
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="", args={})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="", args={})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="", args={})]),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=dispatcher,
            guardrail=self.guardrail,
            feedback_loop=FeedbackLoop(max_retries=3),
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("bad call")
        assert "3次" in result or "无效" in result