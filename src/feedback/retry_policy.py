from src.core.types import FailureCategory, RetryAction, RetryDecision


class RetryPolicy:
    def __init__(self, max_retries: int = 3):
        self._max_retries = max_retries
        self._decisions = {
            FailureCategory.TEST_FAILURE: RetryAction.RETRY,
            FailureCategory.SHELL_ERROR: RetryAction.RETRY,
            FailureCategory.LINT_ERROR: RetryAction.AUTO_FIX,
            FailureCategory.GUARDRAIL_BLOCK: RetryAction.HITL,
            FailureCategory.PERMISSION_ERROR: RetryAction.STOP,
            FailureCategory.SUCCESS: RetryAction.CONTINUE,
        }
        self._reasons = {
            FailureCategory.TEST_FAILURE: "Test failure detected",
            FailureCategory.SHELL_ERROR: "Shell command execution error",
            FailureCategory.LINT_ERROR: "Lint issues found",
            FailureCategory.GUARDRAIL_BLOCK: "Guardrail blocked the action",
            FailureCategory.PERMISSION_ERROR: "Permission denied",
            FailureCategory.SUCCESS: "Operation completed successfully",
        }

    def decide(self, category: FailureCategory, retry_count: int) -> RetryDecision:
        """Decide next action based on failure category and retry count.
        
        Args:
            category: Type of failure detected
            retry_count: Number of retries already attempted
            
        Returns:
            RetryDecision with action, reason, and max_retries
        """
        base_action = self._decisions.get(category, RetryAction.STOP)

        if base_action in (RetryAction.RETRY, RetryAction.AUTO_FIX):
            if retry_count >= self._max_retries:
                return RetryDecision(
                    action=RetryAction.HITL,
                    reason=f"Exceeded max retries ({self._max_retries}) for {category.value}",
                    max_retries=self._max_retries,
                )

        return RetryDecision(
            action=base_action,
            reason=self._reasons.get(category, "Unknown failure"),
            max_retries=self._max_retries,
        )