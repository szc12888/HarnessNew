# tests/test_analyzer.py
from src.core.types import ToolResult, ToolStatus, FailureCategory, Feedback
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier


class TestFeedbackAnalyzer:
    def test_success_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.SUCCESS, data="3 passed")
        feedback = analyzer.analyze(result, "run_test")
        assert feedback.category == FailureCategory.SUCCESS
        assert feedback.summary == "Success"
        assert feedback.details == "3 passed"

    def test_test_failure_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed, 2 passed")
        feedback = analyzer.analyze(result, "run_test")
        assert feedback.category == FailureCategory.TEST_FAILURE
        assert feedback.summary == "Test failure"
        assert feedback.details == "1 failed, 2 passed"

    def test_shell_error_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="command not found")
        feedback = analyzer.analyze(result, "shell")
        assert feedback.category == FailureCategory.SHELL_ERROR
        assert feedback.summary == "Shell error"
        assert feedback.details == "command not found"

    def test_success_with_other_tool(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.SUCCESS, data="file written")
        feedback = analyzer.analyze(result, "write_file")
        assert feedback.category == FailureCategory.SUCCESS
        assert feedback.summary == "Success"
        assert feedback.details == "file written"

    def test_unknown_tool_error_fallback(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="something went wrong")
        feedback = analyzer.analyze(result, "unknown_tool")
        assert feedback.category == FailureCategory.SHELL_ERROR
        assert feedback.summary == "Error"
        assert feedback.details == "something went wrong"

    def test_permission_error_detected_from_text(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="PermissionError: [Errno 13] Permission denied")
        feedback = analyzer.analyze(result, "write_file")
        assert feedback.category == FailureCategory.PERMISSION_ERROR

    def test_lint_error_detected_from_text(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="flake8: E501 line too long (82 chars)")
        feedback = analyzer.analyze(result, "shell")
        assert feedback.category == FailureCategory.LINT_ERROR

    def test_generic_error_still_shell_error(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="command not found: foo")
        feedback = analyzer.analyze(result, "shell")
        assert feedback.category == FailureCategory.SHELL_ERROR


class TestFailureClassifier:
    def test_classify_test_failure(self):
        fb = Feedback(category=FailureCategory.TEST_FAILURE, summary="test failed")
        result = FailureClassifier.classify(fb)
        assert result == FailureCategory.TEST_FAILURE

    def test_classify_shell_error(self):
        fb = Feedback(category=FailureCategory.SHELL_ERROR, summary="cmd failed")
        result = FailureClassifier.classify(fb)
        assert result == FailureCategory.SHELL_ERROR

    def test_classify_success(self):
        fb = Feedback(category=FailureCategory.SUCCESS, summary="ok")
        result = FailureClassifier.classify(fb)
        assert result == FailureCategory.SUCCESS