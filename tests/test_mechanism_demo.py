from src.core.types import ToolCall, ToolResult, ToolStatus, Message, FailureCategory, RetryAction, GuardResult
from src.llm.provider import ChatResponse
from src.llm.mock_provider import MockProvider
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.tools.base import Tool
from src.guardrail.guardrail import Guardrail
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.agent_runner import AgentRunner
import tempfile
import os


class TestMechanismDemo:
    def _make_runner(self, mock_responses, dispatcher, guardrail=None):
        session = SessionMemory()
        ws = tempfile.mkdtemp()
        return AgentRunner(
            provider=MockProvider(mock_responses),
            dispatcher=dispatcher,
            guardrail=guardrail or Guardrail(workspace=ws, blacklist=[], confirm_list=[]),
            feedback_loop=FeedbackLoop(max_retries=3),
            context_builder=ContextBuilder(session, ProjectMemory(os.path.join(ws, "mem.json"))),
            session_memory=session,
            max_iterations=5,
        )

    def test_demo1_guardrail_blocks_dangerous_command(self):
        guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
        result = guard.check(ToolCall(name="shell", args={"command": "rm -rf /"}))
        assert result == GuardResult.BLOCK

    def test_demo2_feedback_loop_causes_retry_after_failure(self):
        class FailingThenPassingTool(Tool):
            def __init__(self):
                self.call_count = 0

            @property
            def name(self) -> str:
                return "run_test"

            @property
            def description(self) -> str:
                return "Run tests"

            @property
            def parameters(self) -> dict:
                return {"type": "object", "properties": {}}

            def execute(self, params: dict) -> ToolResult:
                self.call_count += 1
                if self.call_count == 1:
                    return ToolResult(status=ToolStatus.ERROR, error="1 failed")
                return ToolResult(status=ToolStatus.SUCCESS, data="3 passed")

        dispatcher = ToolDispatcher()
        tool = FailingThenPassingTool()
        dispatcher.register(tool)

        runner = self._make_runner(
            mock_responses=[
                ChatResponse(content="", tool_calls=[ToolCall(name="run_test", args={})]),
                ChatResponse(content="", tool_calls=[ToolCall(name="run_test", args={})]),
                ChatResponse(content="All tests pass"),
            ],
            dispatcher=dispatcher,
        )
        result = runner.run("run tests")
        assert "All tests pass" in result
        assert tool.call_count == 2

    def test_demo3_retry_policy_all_five_branches(self):
        policy = RetryPolicy(max_retries=3)

        d1 = policy.decide(FailureCategory.SUCCESS, 0)
        assert d1.action == RetryAction.CONTINUE

        d2 = policy.decide(FailureCategory.TEST_FAILURE, 0)
        assert d2.action == RetryAction.RETRY

        d3 = policy.decide(FailureCategory.LINT_ERROR, 0)
        assert d3.action == RetryAction.AUTO_FIX

        d4 = policy.decide(FailureCategory.GUARDRAIL_BLOCK, 0)
        assert d4.action == RetryAction.HITL

        d5 = policy.decide(FailureCategory.PERMISSION_ERROR, 0)
        assert d5.action == RetryAction.STOP

    def test_demo4_retry_exceeds_limit_triggers_hitl(self):
        policy = RetryPolicy(max_retries=3)
        decision = policy.decide(FailureCategory.TEST_FAILURE, 3)
        assert decision.action == RetryAction.HITL