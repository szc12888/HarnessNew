from src.core.types import Feedback, FailureCategory


class FailureClassifier:
    @staticmethod
    def classify(feedback: Feedback) -> FailureCategory:
        return feedback.category