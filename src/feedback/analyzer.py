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
        return self._classify_by_error_text(result.error or "", tool_name)

    def _classify_by_error_text(self, error: str, tool_name: str = "") -> Feedback:
        lower = error.lower()
        if "permission" in lower or "access denied" in lower or "errno 13" in lower:
            return Feedback(
                category=FailureCategory.PERMISSION_ERROR,
                summary="Permission error",
                details=error,
            )
        if "lint" in lower or "flake8" in lower or "pylint" in lower or "e501" in lower or "line too long" in lower:
            return Feedback(
                category=FailureCategory.LINT_ERROR,
                summary="Lint error",
                details=error,
            )
        fallback_summary = "Shell error" if tool_name == "shell" else "Error"
        return Feedback(
            category=FailureCategory.SHELL_ERROR,
            summary=fallback_summary,
            details=error,
        )