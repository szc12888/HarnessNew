from src.core.types import Feedback, FailureCategory
from src.feedback.formatter import FeedbackFormatter


class TestFeedbackFormatter:
    def test_format_test_failure(self):
        formatter = FeedbackFormatter()
        feedback = Feedback(
            category=FailureCategory.TEST_FAILURE,
            summary="Test failure",
            details="AssertionError: expected 2, got 3",
        )
        result = formatter.format(feedback)
        assert result.status == "error"
        assert result.type == "test_failure"
        assert result.summary == "Test failure"
        assert result.details == "AssertionError: expected 2, got 3"
        assert "test" in result.suggestion.lower()

    def test_format_shell_error(self):
        formatter = FeedbackFormatter()
        feedback = Feedback(
            category=FailureCategory.SHELL_ERROR,
            summary="Shell error",
            details="command not found: python",
        )
        result = formatter.format(feedback)
        assert result.status == "error"
        assert result.type == "shell_error"
        assert result.summary == "Shell error"
        assert result.details == "command not found: python"
        assert "command" in result.suggestion.lower()

    def test_format_success(self):
        formatter = FeedbackFormatter()
        feedback = Feedback(
            category=FailureCategory.SUCCESS,
            summary="Success",
            details="All tests passed",
        )
        result = formatter.format(feedback)
        assert result.status == "success"
        assert result.type == "success"
        assert result.summary == "Success"
        assert result.details == "All tests passed"
        assert result.suggestion == ""

    def test_format_guardrail_block(self):
        formatter = FeedbackFormatter()
        feedback = Feedback(
            category=FailureCategory.GUARDRAIL_BLOCK,
            summary="Guardrail blocked",
            details="Command 'rm -rf /' is blocked",
        )
        result = formatter.format(feedback)
        assert result.status == "error"
        assert result.type == "guardrail_block"
        assert result.summary == "Guardrail blocked"
        assert "blocked" in result.suggestion.lower()
        assert result.details == "Command 'rm -rf /' is blocked"

    def test_format_lint_error(self):
        formatter = FeedbackFormatter()
        feedback = Feedback(
            category=FailureCategory.LINT_ERROR,
            summary="Lint error",
            details="E501 line too long",
        )
        result = formatter.format(feedback)
        assert result.status == "error"
        assert result.type == "lint_error"
        assert result.summary == "Lint error"
        assert result.details == "E501 line too long"
        assert "lint" in result.suggestion.lower()

    def test_format_permission_error(self):
        formatter = FeedbackFormatter()
        feedback = Feedback(
            category=FailureCategory.PERMISSION_ERROR,
            summary="Permission denied",
            details="PermissionError: access denied",
        )
        result = formatter.format(feedback)
        assert result.status == "error"
        assert result.type == "permission_error"
        assert result.summary == "Permission denied"
        assert result.details == "PermissionError: access denied"
        assert "permission" in result.suggestion.lower()