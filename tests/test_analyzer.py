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

    def test_test_failure_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed, 2 passed")
        feedback = analyzer.analyze(result, "run_test")
        assert feedback.category == FailureCategory.TEST_FAILURE

    def test_shell_error_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="command not found")
        feedback = analyzer.analyze(result, "shell")
        assert feedback.category == FailureCategory.SHELL_ERROR

    def test_success_with_other_tool(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.SUCCESS, data="file written")
        feedback = analyzer.analyze(result, "write_file")
        assert feedback.category == FailureCategory.SUCCESS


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