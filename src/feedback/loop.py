from src.core.types import ToolResult, RetryDecision, StructuredFeedback
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy


class FeedbackLoop:
    def __init__(self, max_retries: int = 3):
        self._analyzer = FeedbackAnalyzer()
        self._classifier = FailureClassifier()
        self._formatter = FeedbackFormatter()
        self._retry_policy = RetryPolicy(max_retries=max_retries)

    def process(self, result: ToolResult, tool_name: str, retry_count: int) -> RetryDecision:
        feedback = self._analyzer.analyze(result, tool_name)
        category = self._classifier.classify(feedback)
        return self._retry_policy.decide(category, retry_count)

    def build_feedback(self, result: ToolResult, tool_name: str) -> StructuredFeedback:
        feedback = self._analyzer.analyze(result, tool_name)
        return self._formatter.format(feedback)