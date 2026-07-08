from src.core.types import (
    ToolResult, ToolStatus, FailureCategory, RetryAction, Message
)
from src.llm.provider import ChatResponse
from src.feedback.loop import FeedbackLoop


class TestFeedbackLoop:
    def test_process_success_returns_continue(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.SUCCESS, data="3 passed")
        decision = loop.process(result, "run_test", 0)
        assert decision.action == RetryAction.CONTINUE

    def test_process_test_failure_returns_retry(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed")
        decision = loop.process(result, "run_test", 0)
        assert decision.action == RetryAction.RETRY

    def test_process_test_failure_exceeded_returns_hitl(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed")
        decision = loop.process(result, "run_test", 3)
        assert decision.action == RetryAction.HITL

    def test_process_shell_error_returns_retry(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.ERROR, error="command not found")
        decision = loop.process(result, "shell", 0)
        assert decision.action == RetryAction.RETRY

    def test_process_guardrail_block_returns_hitl(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.ERROR, error="blocked")
        decision = loop.process(result, "shell", 0)
        assert decision.action == RetryAction.HITL

    def test_process_returns_structured_feedback(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed")
        feedback = loop.build_feedback(result, "run_test")
        assert feedback.status == "error"
        assert feedback.type == "test_failure"
        assert feedback.details == "1 failed"
        assert len(feedback.suggestion) > 0

    def test_process_success_feedback(self):
        loop = FeedbackLoop(max_retries=3)
        result = ToolResult(status=ToolStatus.SUCCESS, data="all passed")
        feedback = loop.build_feedback(result, "run_test")
        assert feedback.status == "success"
        assert feedback.type == "success"
        assert feedback.details == "all passed"