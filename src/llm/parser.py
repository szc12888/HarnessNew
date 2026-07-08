from src.core.types import ToolCall, Message
from src.llm.provider import ChatResponse


class ActionParser:
    def parse(self, response: ChatResponse) -> ToolCall | Message:
        if response.tool_calls and len(response.tool_calls) > 0:
            return response.tool_calls[0]
        return Message(role="assistant", content=response.content)