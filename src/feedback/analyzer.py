from src.core.types import ToolResult, ToolStatus, Feedback, FailureCategory


class FeedbackAnalyzer:
    def analyze(self, result: ToolResult, tool_name: str) -> Feedback:
        if result.status == ToolStatus.SUCCESS:
            return Feedback(
                category=FailureCategory.SUCCESS,
                summary="Success",
                details=result.data,
            )
        if tool_name == "run_test":
            return Feedback(
                category=FailureCategory.TEST_FAILURE,
                summary="Test failure",
                details=result.error,
            )
        if tool_name == "shell":
            return Feedback(
                category=FailureCategory.SHELL_ERROR,
                summary="Shell error",
                details=result.error,
            )
        return Feedback(
            category=FailureCategory.SHELL_ERROR,
            summary="Error",
            details=result.error,
        )