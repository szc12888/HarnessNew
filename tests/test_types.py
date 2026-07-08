# tests/test_types.py
from src.core.types import (
    ToolCall, ToolStatus, ToolResult,
    FailureCategory, Feedback,
    RetryAction, RetryDecision,
    StructuredFeedback, Message,
    GuardResult,
)


def test_tool_call_creation():
    tc = ToolCall(name="read_file", args={"path": "test.py"})
    assert tc.name == "read_file"
    assert tc.args == {"path": "test.py"}


def test_tool_call_default_factory():
    tc = ToolCall(name="read_file")
    assert tc.name == "read_file"
    assert tc.args == {}  # default_factory=dict


def test_tool_result_success():
    tr = ToolResult(status=ToolStatus.SUCCESS, data="content", error="")
    assert tr.status == ToolStatus.SUCCESS
    assert tr.data == "content"


def test_tool_result_error():
    tr = ToolResult(status=ToolStatus.ERROR, data="", error="file not found")
    assert tr.status == ToolStatus.ERROR
    assert tr.error == "file not found"


def test_failure_category_values():
    assert FailureCategory.TEST_FAILURE.value == "test_failure"
    assert FailureCategory.SHELL_ERROR.value == "shell_error"
    assert FailureCategory.LINT_ERROR.value == "lint_error"
    assert FailureCategory.GUARDRAIL_BLOCK.value == "guardrail_block"
    assert FailureCategory.PERMISSION_ERROR.value == "permission_error"
    assert FailureCategory.SUCCESS.value == "success"


def test_feedback_creation():
    fb = Feedback(category=FailureCategory.SUCCESS, summary="ok", details="all passed")
    assert fb.category == FailureCategory.SUCCESS
    assert fb.summary == "ok"
    assert fb.details == "all passed"


def test_retry_action_values():
    assert RetryAction.RETRY.value == "retry"
    assert RetryAction.AUTO_FIX.value == "auto_fix"
    assert RetryAction.HITL.value == "hitl"
    assert RetryAction.STOP.value == "stop"
    assert RetryAction.CONTINUE.value == "continue"


def test_retry_decision_creation():
    rd = RetryDecision(action=RetryAction.RETRY, reason="test failed", max_retries=3)
    assert rd.action == RetryAction.RETRY
    assert rd.reason == "test failed"
    assert rd.max_retries == 3


def test_structured_feedback_creation():
    sf = StructuredFeedback(status="error", type="test_failure", summary="failed", details="3 tests failed", suggestion="check logic")
    assert sf.status == "error"
    assert sf.type == "test_failure"
    assert sf.summary == "failed"
    assert sf.details == "3 tests failed"
    assert sf.suggestion == "check logic"


def test_message_creation():
    msg = Message(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"


def test_guard_result_values():
    assert GuardResult.PASS.value == "pass"
    assert GuardResult.BLOCK.value == "block"
    assert GuardResult.NEED_CONFIRM.value == "need_confirm"