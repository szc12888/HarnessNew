from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from src.core.types import ToolCall, Message


@dataclass
class ToolSchema:
    function_name: str
    description: str
    parameters: dict = field(default_factory=dict)


@dataclass
class ChatResponse:
    content: str = ""
    tool_calls: list[ToolCall] | None = None


class LLMProvider(ABC):
    @abstractmethod
    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        ...

    @abstractmethod
    def tool_schema(self) -> list[ToolSchema]:
        ...