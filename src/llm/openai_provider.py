import json
import logging
import re

from openai import OpenAI

from src.core.types import Message, ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.llm.parser import unescape_json_string

logger = logging.getLogger(__name__)


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str | None = None, max_tokens: int = 4096):
        kwargs = {"api_key": api_key, "timeout": 60, "max_retries": 2}
        if base_url:
            kwargs["base_url"] = base_url
        self._api_key = api_key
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
        try:
            response = self._client.chat.completions.create(**kwargs)
        except Exception as e:
            detail = str(e) or ""
            # 异常详情可能含 API key，先打码再记录（logger.exception 会把原始
            # 异常消息带 traceback 全量写入日志，故此处不用）
            if self._api_key and detail:
                detail = detail.replace(self._api_key, "***")
            logger.error("LLM API 调用失败（%s）：%s", type(e).__name__, detail or "无详细信息")
            raise RuntimeError(
                f"LLM 服务调用失败（{type(e).__name__}）：{detail or '无详细信息'}，请检查网络连接、API Key 与账户余额"
            ) from e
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
                    logger.warning("Tool call %s 参数为空，将按原样分发执行（预计执行失败）", name)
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
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
                logger.warning("工具参数不是 JSON 对象（type=%s），已丢弃", type(parsed).__name__)
                return {}
        except json.JSONDecodeError:
            logger.warning("Failed to parse tool arguments (length=%d), attempting repair", len(raw))
            return self._repair_arguments(raw)
        return {}

    def _repair_arguments(self, raw: str) -> dict:
        """尝试从截断的 JSON 中提取 path / content / command 字段"""
        result = {}
        m = re.search(r'"path"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
        if m:
            result["path"] = unescape_json_string(m.group(1))
        m = re.search(r'"content"\s*:\s*"', raw)
        if m:
            start = m.end()
            remainder = raw[start:]
            raw_content = []
            i = 0
            while i < len(remainder):
                ch = remainder[i]
                if ch == '\\' and i + 1 < len(remainder):
                    raw_content.append(ch)
                    raw_content.append(remainder[i + 1])
                    i += 2
                elif ch == '"':
                    break
                else:
                    raw_content.append(ch)
                    i += 1
            result["content"] = unescape_json_string("".join(raw_content))
        m = re.search(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
        if m:
            result["command"] = unescape_json_string(m.group(1))
        if result:
            logger.info("Repaired arguments: keys=%s", list(result.keys()))
        return result

    def tool_schema(self) -> list[ToolSchema]:
        return []