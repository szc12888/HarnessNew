from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.core.types import Message


class MockProvider(LLMProvider):
    def __init__(self, mock_responses: list[ChatResponse] | None = None, strict: bool = True):
        self._responses = mock_responses or []
        self._index = 0
        self._strict = strict

    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        if self._index >= len(self._responses):
            if self._strict:
                raise RuntimeError(
                    f"mock 响应序列耗尽（已消费 {len(self._responses)} 条），疑似测试配置错误：请检查提供的 mock 响应数量"
                )
            return ChatResponse(content="")
        response = self._responses[self._index]
        self._index += 1
        return response

    def tool_schema(self) -> list[ToolSchema]:
        return []