from dataclasses import dataclass, field
from enum import Enum


class ToolStatus(Enum):
    SUCCESS = "success"
    ERROR = "error"


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class ToolResult:
    status: ToolStatus
    data: str = ""
    error: str = ""


class FailureCategory(Enum):
    TEST_FAILURE = "test_failure"
    SHELL_ERROR = "shell_error"
    LINT_ERROR = "lint_error"
    GUARDRAIL_BLOCK = "guardrail_block"
    PERMISSION_ERROR = "permission_error"
    SUCCESS = "success"


@dataclass
class Feedback:
    category: FailureCategory
    summary: str = ""
    details: str = ""


class RetryAction(Enum):
    RETRY = "retry"
    AUTO_FIX = "auto_fix"
    HITL = "hitl"
    STOP = "stop"
    CONTINUE = "continue"


@dataclass
class RetryDecision:
    action: RetryAction
    reason: str = ""
    max_retries: int = 3


@dataclass
class StructuredFeedback:
    status: str = ""
    type: str = ""
    summary: str = ""
    details: str = ""
    suggestion: str = ""


@dataclass
class Message:
    role: str
    content: str


class GuardResult(Enum):
    PASS = "pass"
    BLOCK = "block"
    NEED_CONFIRM = "need_confirm"