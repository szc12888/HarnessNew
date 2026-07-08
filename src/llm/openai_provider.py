import json
from openai import OpenAI
from src.core.types import Message, ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str | None = None, max_tokens: int = 4096):
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = OpenAI(**kwargs)
        self._model = model
        self._max_tokens = max_tokens

    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        msgs = []
        for m in messages:
            role = m.role if m.role != "tool" else "assistant"
            msgs.append({"role": role, "content": m.content})
        kwargs = {
            "model": self._model,
            "messages": msgs,
            "max_tokens": self._max_tokens,
        }
        if tools:
            kwargs["tools"] = [{"type": "function", "function": {
                "name": t.function_name,
                "description": t.description,
                "parameters": t.parameters,
            }} for t in tools]
        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0].message
        tool_calls = None
        if choice.tool_calls:
            tool_calls = []
            for tc in choice.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append(ToolCall(name=tc.function.name, args=args))
        return ChatResponse(content=choice.content or "", tool_calls=tool_calls)

    def tool_schema(self) -> list[ToolSchema]:
        return []