from src.core.types import FailureCategory, RetryAction
from src.feedback.retry_policy import RetryPolicy


def test_test_failure_first_retry():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.TEST_FAILURE, 0)
    assert decision.action == RetryAction.RETRY


def test_test_failure_last_retry():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.TEST_FAILURE, 2)
    assert decision.action == RetryAction.RETRY


def test_test_failure_exceeded():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.TEST_FAILURE, 3)
    assert decision.action == RetryAction.HITL


def test_shell_error_retry():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.SHELL_ERROR, 0)
    assert decision.action == RetryAction.RETRY


def test_shell_error_exceeded():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.SHELL_ERROR, 3)
    assert decision.action == RetryAction.HITL


def test_lint_error_auto_fix():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.LINT_ERROR, 0)
    assert decision.action == RetryAction.AUTO_FIX


def test_lint_error_exceeded():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.LINT_ERROR, 3)
    assert decision.action == RetryAction.HITL


def test_guardrail_block_hitl():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.GUARDRAIL_BLOCK, 0)
    assert decision.action == RetryAction.HITL


def test_permission_error_stop():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.PERMISSION_ERROR, 0)
    assert decision.action == RetryAction.STOP


def test_success_continue():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.SUCCESS, 0)
    assert decision.action == RetryAction.CONTINUE


def test_retry_decision_includes_reason():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.TEST_FAILURE, 0)
    assert decision.action == RetryAction.RETRY
    assert len(decision.reason) > 0
    assert decision.max_retries == 3


def test_custom_max_retries():
    policy = RetryPolicy(max_retries=5)
    decision = policy.decide(FailureCategory.TEST_FAILURE, 4)
    assert decision.action == RetryAction.RETRY
    decision = policy.decide(FailureCategory.TEST_FAILURE, 5)
    assert decision.action == RetryAction.HITL


def test_retry_count_exceeds_max():
    policy = RetryPolicy(max_retries=3)
    decision = policy.decide(FailureCategory.TEST_FAILURE, 5)
    assert decision.action == RetryAction.HITL