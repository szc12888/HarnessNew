from src.core.types import Feedback, FailureCategory, StructuredFeedback


class FeedbackFormatter:
    def format(self, feedback: Feedback) -> StructuredFeedback:
        status = "success" if feedback.category == FailureCategory.SUCCESS else "error"
        suggestion = self._suggestion_for(feedback.category)
        return StructuredFeedback(
            status=status,
            type=feedback.category.value,
            summary=feedback.summary,
            details=feedback.details,
            suggestion=suggestion,
        )

    def _suggestion_for(self, category: FailureCategory) -> str:
        suggestions = {
            FailureCategory.TEST_FAILURE: "Review the test output and fix the code to make tests pass.",
            FailureCategory.SHELL_ERROR: "Check the command syntax, arguments, and environment.",
            FailureCategory.LINT_ERROR: "Fix the lint issues reported in the output.",
            FailureCategory.GUARDRAIL_BLOCK: "The requested action is blocked by safety rules.",
            FailureCategory.PERMISSION_ERROR: "Check file permissions and try again.",
            FailureCategory.SUCCESS: "",
        }
        return suggestions.get(category, "")