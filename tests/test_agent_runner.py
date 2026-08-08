from src.core.types import ToolCall, ToolResult, ToolStatus, RetryAction
from src.llm.provider import ChatResponse
from src.llm.mock_provider import MockProvider
from src.tools.base import Tool
from src.tools.dispatcher import ToolDispatcher
from src.tools.write_file import WriteFileTool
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

    def test_runner_empty_response_returns_hint(self):
        # LLM 空响应不应误判为任务完成（不再返回 "Done."），应给出可操作的提示
        provider = MockProvider([ChatResponse(content="")])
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
        assert result != "Done."
        assert "未返回有效响应" in result

    def test_empty_response_stored_in_history(self):
        # 空响应提示也应写入历史，恢复会话时模型知道上一次"没回应"
        provider = MockProvider([ChatResponse(content="")])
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
        assert "未返回有效响应" in result
        history = self.session.load("history")
        assert history[-1]["role"] == "assistant"
        assert "未返回有效响应" in history[-1]["content"]

    def test_anti_loop_stops_repeated_same_call(self):
        # 同一工具同一参数连续 3 次调用应被熔断，不能只靠 max_iterations 兜底
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "same"})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "same"})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "same"})]),
            ChatResponse(content="never reached"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("loop")
        assert "已停止" in result and "重复" in result

    def test_anti_loop_allows_different_args(self):
        # 参数不同属于正常推进，不应熔断
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "a"})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "b"})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "c"})]),
            ChatResponse(content="done finally"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("loop")
        assert result == "done finally"

    def test_anti_loop_large_args_same_prefix_not_broken(self):
        # 大 content 参数仅前 100 字符相同、内容不同，不应被指纹截断碰撞误熔断
        big_a = "x" * 100 + "AAA"
        big_b = "x" * 100 + "BBB"
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": big_a})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": big_b})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": big_a})]),
            ChatResponse(content="finished ok"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=self.dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("loop")
        assert "finished ok" in result

    def test_anti_loop_same_path_different_content_not_broken(self):
        # write_file 同 path 不同 content（前 100 字符相同）不应被指纹截断碰撞误熔断
        wf_dispatcher = ToolDispatcher()
        wf_dispatcher.register(WriteFileTool())
        content_a = "x" * 100 + "AAA"
        content_b = "x" * 100 + "BBB"
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="write_file", args={"path": os.path.join(self.tmpdir, "a.txt"), "content": content_a})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="write_file", args={"path": os.path.join(self.tmpdir, "a.txt"), "content": content_b})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="write_file", args={"path": os.path.join(self.tmpdir, "a.txt"), "content": content_a})]),
            ChatResponse(content="finished writing"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=wf_dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("write files")
        assert "finished writing" in result

    def test_anti_loop_same_path_content_triple_broken(self):
        # 同 path+content 连续 3 次仍应熔断（全量哈希不改变相同内容的判定）
        wf_dispatcher = ToolDispatcher()
        wf_dispatcher.register(WriteFileTool())
        content = "y" * 300
        args = {"path": os.path.join(self.tmpdir, "a.txt"), "content": content}
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="write_file", args=args)]),
            ChatResponse(content="", tool_calls=[ToolCall(name="write_file", args=args)]),
            ChatResponse(content="", tool_calls=[ToolCall(name="write_file", args=args)]),
            ChatResponse(content="never reached"),
        ]
        provider = MockProvider(responses)
        runner = AgentRunner(
            provider=provider,
            dispatcher=wf_dispatcher,
            guardrail=self.guardrail,
            feedback_loop=self.feedback_loop,
            context_builder=self.context_builder,
            session_memory=self.session,
            max_iterations=10,
        )
        result = runner.run("write files")
        assert "已停止" in result and "重复" in result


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
        # 重试超限后正确进入 HITL 流程；失败重试不参与反环熔断（那是针对成功死环的防线）
        fail_dispatcher = ToolDispatcher()
        fail_dispatcher.register(FailingEchoTool())
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 0})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 1})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 2})]),
        ]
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

    def test_same_failed_args_reach_hitl_not_broken(self):
        # 同一失败命令连续失败 3 次不应被熔断拦截（熔断只针对成功但重复的死环），
        # 第 4 轮（retry_count >= max_retries）应到达 HITL 问询
        fail_dispatcher = ToolDispatcher()
        fail_dispatcher.register(FailingEchoTool())
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={})]),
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
        assert "人工" in result
        assert "重复" not in result

    def test_hitl_user_approves_and_continues(self):
        # 重试超限触发 HITL 后，on_confirm 批准应把决定注入会话并重置重试计数继续执行
        fail_dispatcher = ToolDispatcher()
        fail_dispatcher.register(FailingEchoTool())
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 0})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 1})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 2})]),
            ChatResponse(content="fixed finally"),
        ]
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
        confirms = []

        def on_confirm(msg):
            confirms.append(msg)
            return True

        result = runner.run("do it", on_confirm=on_confirm)
        assert "fixed finally" in result
        assert len(confirms) == 1
        assert "人工介入" in confirms[0]

    def test_hitl_user_rejects_and_stops(self):
        # HITL 决策被用户拒绝时按护栏一致语义停止
        fail_dispatcher = ToolDispatcher()
        fail_dispatcher.register(FailingEchoTool())
        responses = [
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 0})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 1})]),
            ChatResponse(content="", tool_calls=[ToolCall(name="failing_echo", args={"n": 2})]),
        ]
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
        result = runner.run("do it", on_confirm=lambda msg: False)
        assert "取消" in result or "reject" in result.lower()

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