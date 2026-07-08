from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.core.types import Message


class MockProvider(LLMProvider):
    def __init__(self, mock_responses: list[ChatResponse] | None = None):
        self._responses = mock_responses or []
        self._index = 0

    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        if self._index >= len(self._responses):
            return ChatResponse(content="")
        response = self._responses[self._index]
        self._index += 1
        return response

    def tool_schema(self) -> list[ToolSchema]:
        return []