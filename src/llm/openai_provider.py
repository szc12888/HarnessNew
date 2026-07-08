import json
import logging
from openai import OpenAI
from src.core.types import Message, ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema

logger = logging.getLogger(__name__)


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
                args = self._parse_arguments(tc)
                name = tc.function.name if tc.function else ""
                if not name:
                    logger.warning("Tool call missing function name, skipping")
                    continue
                if not args:
                    logger.warning("Tool call %s has empty args, asking LLM to retry", name)
                tool_calls.append(ToolCall(name=name, args=args))
            if not tool_calls:
                tool_calls = None
        content = choice.content or ""
        if not tool_calls and not content:
            content = "请提供具体的工具调用参数或回复文本。"
        return ChatResponse(content=content, tool_calls=tool_calls)

    def _parse_arguments(self, tc) -> dict:
        raw = ""
        try:
            if tc.function and tc.function.arguments:
                raw = tc.function.arguments
                return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Failed to parse tool arguments (length=%d), attempting repair", len(raw))
            return self._repair_arguments(raw)
        return {}

    def _repair_arguments(self, raw: str) -> dict:
        """尝试从截断的 JSON 中提取 path 和 content"""
        import re
        result = {}
        m = re.search(r'"path"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
        if m:
            result["path"] = m.group(1).encode().decode('unicode_escape')
        m = re.search(r'"content"\s*:\s*"', raw)
        if m:
            start = m.end()
            remainder = raw[start:]
            content_chars = []
            i = 0
            while i < len(remainder):
                ch = remainder[i]
                if ch == '\\' and i + 1 < len(remainder):
                    nxt = remainder[i + 1]
                    if nxt == 'n':
                        content_chars.append('\n')
                    elif nxt == 't':
                        content_chars.append('\t')
                    elif nxt == 'r':
                        content_chars.append('\r')
                    elif nxt == '"':
                        content_chars.append('"')
                    elif nxt == '\\':
                        content_chars.append('\\')
                    else:
                        content_chars.append(nxt)
                    i += 2
                elif ch == '"':
                    break
                else:
                    content_chars.append(ch)
                    i += 1
            result["content"] = "".join(content_chars)
        m = re.search(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
        if m:
            result["command"] = m.group(1).encode().decode('unicode_escape')
        if result:
            logger.info("Repaired arguments: keys=%s", list(result.keys()))
        return result

    def tool_schema(self) -> list[ToolSchema]:
        return []