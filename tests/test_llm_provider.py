import logging
import pytest
from unittest.mock import patch, MagicMock

from src.core.types import Message, ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.llm.mock_provider import MockProvider
from src.llm.parser import ActionParser, unescape_json_string
from src.llm.deepseek_provider import DeepSeekProvider
from src.llm.openai_provider import OpenAIProvider


def _mock_openai_response(content="", tool_calls=None):
    """构造 OpenAI 风格的 mock 响应对象"""
    choice = MagicMock()
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls or []
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def _mock_tool_call(name: str, arguments: str):
    tc = MagicMock()
    tc.id = "call_1"
    tc.function.name = name
    tc.function.arguments = arguments
    return tc


def test_cannot_instantiate_abc():
    with pytest.raises(TypeError):
        LLMProvider()


def test_chat_response_text():
    cr = ChatResponse(content="hello")
    assert cr.content == "hello"
    assert cr.tool_calls is None


def test_chat_response_tool_call():
    tc = ToolCall(name="read_file", args={"path": "test.py"})
    cr = ChatResponse(content="", tool_calls=[tc])
    assert cr.content == ""
    assert len(cr.tool_calls) == 1
    assert cr.tool_calls[0].name == "read_file"


def test_tool_schema():
    ts = ToolSchema(
        function_name="read_file",
        description="Read a file",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}},
    )
    assert ts.function_name == "read_file"


class TestMockProvider:
    def test_returns_preset_mock_responses(self):
        tool_call_resp = ChatResponse(
            content="",
            tool_calls=[ToolCall(name="read_file", args={"path": "test.py"})],
        )
        text_resp = ChatResponse(content="hello")
        provider = MockProvider(mock_responses=[tool_call_resp, text_resp])

        first = provider.chat([], [])
        assert first.tool_calls is not None
        assert len(first.tool_calls) == 1
        assert first.tool_calls[0].name == "read_file"

        second = provider.chat([], [])
        assert second.content == "hello"
        assert second.tool_calls is None

    def test_raises_when_exhausted_by_default(self):
        provider = MockProvider(mock_responses=[ChatResponse(content="x")])
        provider.chat([], [])
        with pytest.raises(RuntimeError, match="耗尽"):
            provider.chat([], [])

    def test_raises_when_no_responses(self):
        provider = MockProvider(mock_responses=[])
        with pytest.raises(RuntimeError, match="耗尽"):
            provider.chat([], [])

    def test_non_strict_returns_empty_when_exhausted(self):
        provider = MockProvider(mock_responses=[ChatResponse(content="x")], strict=False)
        provider.chat([], [])
        result = provider.chat([], [])
        assert result.content == ""
        assert result.tool_calls is None

    def test_tool_schema(self):
        provider = MockProvider(mock_responses=[])
        assert provider.tool_schema() == []


class TestUnescapeJsonString:
    def test_preserves_plain_chinese(self):
        assert unescape_json_string("测试文件.py") == "测试文件.py"

    def test_unicode_escape_to_chinese(self):
        assert unescape_json_string("\\u4e2d") == "中"

    def test_common_escapes(self):
        assert unescape_json_string("a\\nb") == "a\nb"
        assert unescape_json_string("a\\tb") == "a\tb"
        assert unescape_json_string("a\\\"b") == 'a"b'
        assert unescape_json_string("a\\\\b") == "a\\b"

    def test_truncated_unicode_escape_keeps_backslash(self):
        # 截断的 \uXXXX：反斜杠一并保留，不做丢弃
        assert unescape_json_string("\\u4e2") == "\\u4e2"
        assert unescape_json_string("\\u") == "\\u"

    def test_invalid_unicode_escape_keeps_backslash(self):
        assert unescape_json_string("\\uZZZZ") == "\\uZZZZ"

    def test_surrogate_pair_combined(self):
        assert unescape_json_string("\\ud83d\\ude00") == "😀"
        assert unescape_json_string("a\\ud83d\\ude00b") == "a😀b"

    def test_uppercase_surrogate_pair_combined(self):
        assert unescape_json_string("\\uD83D\\uDE00") == "😀"

    def test_lone_surrogate_kept_literal(self):
        # 孤立代理保留字面量，不产出孤立 surrogate（否则写 UTF-8 文件会炸）
        assert unescape_json_string("\\ud83d") == "\\ud83d"
        assert unescape_json_string("\\ude00") == "\\ude00"
        assert unescape_json_string("\\ud83d\\uZZZZ") == "\\ud83d\\uZZZZ"
        unescape_json_string("\\ud83d").encode("utf-8")


class TestTruncatedJsonRepair:
    def test_deepseek_repair_preserves_chinese_path(self):
        provider = DeepSeekProvider(api_key="test-key")
        raw = '{"path": "测试文件.py"'
        result = provider._repair_arguments(raw)
        assert result["path"] == "测试文件.py"

    def test_openai_repair_preserves_chinese_path(self):
        provider = OpenAIProvider(api_key="test-key")
        raw = '{"path": "测试文件.py"'
        result = provider._repair_arguments(raw)
        assert result["path"] == "测试文件.py"

    def test_deepseek_repair_handles_newline_escape(self):
        provider = DeepSeekProvider(api_key="test-key")
        raw = '{"path": "a.py", "content": "第一行\\n第二行'
        result = provider._repair_arguments(raw)
        assert result["path"] == "a.py"
        assert result["content"] == "第一行\n第二行"

    def test_openai_repair_handles_unicode_escape(self):
        provider = OpenAIProvider(api_key="test-key")
        raw = '{"command": "\\u4e2d\\u6587\\u547d\\u4ee4"'
        result = provider._repair_arguments(raw)
        assert result["command"] == "中文命令"

    def test_deepseek_repair_handles_escaped_quote_in_content(self):
        provider = DeepSeekProvider(api_key="test-key")
        raw = '{"path": "b.py", "content": "他说：\\"你好\\"'
        result = provider._repair_arguments(raw)
        assert result["content"] == '他说："你好"'


class TestProviderChat:
    def test_deepseek_client_uses_timeout_and_max_retries(self, monkeypatch):
        captured = {}

        class FakeOpenAI:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        monkeypatch.setattr("src.llm.deepseek_provider.OpenAI", FakeOpenAI)
        DeepSeekProvider(api_key="sk-test")
        assert captured.get("timeout") == 60
        assert captured.get("max_retries") == 2

    def test_openai_client_uses_timeout_and_max_retries(self, monkeypatch):
        captured = {}

        class FakeOpenAI:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        monkeypatch.setattr("src.llm.openai_provider.OpenAI", FakeOpenAI)
        OpenAIProvider(api_key="sk-test", base_url="https://example.com")
        assert captured.get("timeout") == 60
        assert captured.get("max_retries") == 2

    def test_deepseek_wraps_api_error_without_leaking_key(self, monkeypatch):
        api_key = "sk-secret-123"

        class FakeClient:
            @property
            def chat(self):
                class _Completions:
                    def create(self, **kwargs):
                        raise RuntimeError(f"401 Invalid API key provided: {api_key}")
                return _Completions()

        monkeypatch.setattr("src.llm.deepseek_provider.OpenAI", lambda **kw: FakeClient())
        provider = DeepSeekProvider(api_key=api_key)
        with pytest.raises(RuntimeError) as exc_info:
            provider.chat([Message(role="user", content="hi")], [])
        message = str(exc_info.value)
        assert "LLM" in message
        assert api_key not in message

    def test_openai_wraps_api_error_without_leaking_key(self, monkeypatch):
        api_key = "sk-secret-456"

        class FakeClient:
            @property
            def chat(self):
                class _Completions:
                    def create(self, **kwargs):
                        raise RuntimeError(f"rate limited, key={api_key}")
                return _Completions()

        monkeypatch.setattr("src.llm.openai_provider.OpenAI", lambda **kw: FakeClient())
        provider = OpenAIProvider(api_key=api_key)
        with pytest.raises(RuntimeError) as exc_info:
            provider.chat([Message(role="user", content="hi")], [])
        message = str(exc_info.value)
        assert "LLM" in message
        assert api_key not in message

    def test_empty_args_tool_call_still_dispatched_with_accurate_log(self, caplog):
        with patch("src.llm.deepseek_provider.OpenAI") as mock_openai_class:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = _mock_openai_response(
                content="", tool_calls=[_mock_tool_call("read_file", "")]
            )
            mock_openai_class.return_value = mock_client
            provider = DeepSeekProvider(api_key="test-key")
            with caplog.at_level(logging.WARNING):
                response = provider.chat([Message(role="user", content="read file")], [])

        assert response.tool_calls is not None
        assert len(response.tool_calls) == 1
        assert response.tool_calls[0].name == "read_file"
        assert response.tool_calls[0].args == {}
        log_text = " ".join(r.message for r in caplog.records)
        assert "分发" in log_text

    def test_non_dict_json_arguments_returned_as_empty_dict(self, caplog):
        with patch("src.llm.openai_provider.OpenAI") as mock_openai_class:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = _mock_openai_response(
                content="", tool_calls=[_mock_tool_call("shell", "[1, 2, 3]")]
            )
            mock_openai_class.return_value = mock_client
            provider = OpenAIProvider(api_key="test-key")
            with caplog.at_level(logging.WARNING):
                response = provider.chat([Message(role="user", content="run")], [])

        assert response.tool_calls is not None
        assert response.tool_calls[0].args == {}
        log_text = " ".join(r.message for r in caplog.records)
        assert "不是 JSON 对象" in log_text

    def test_valid_dict_arguments_parsed_normally(self):
        with patch("src.llm.deepseek_provider.OpenAI") as mock_openai_class:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = _mock_openai_response(
                content="", tool_calls=[_mock_tool_call("read_file", '{"path": "a.py"}')]
            )
            mock_openai_class.return_value = mock_client
            provider = DeepSeekProvider(api_key="test-key")
            response = provider.chat([Message(role="user", content="read")], [])

        assert response.tool_calls[0].args == {"path": "a.py"}


class TestProviderLogRedaction:
    def test_deepseek_error_log_masks_api_key(self, caplog, monkeypatch):
        api_key = "sk-secret-redact-111"

        class FakeClient:
            @property
            def chat(self):
                class _Completions:
                    def create(self, **kwargs):
                        raise RuntimeError(f"401 Invalid API key provided: {api_key}")
                return _Completions()

        monkeypatch.setattr("src.llm.deepseek_provider.OpenAI", lambda **kw: FakeClient())
        provider = DeepSeekProvider(api_key=api_key)
        with caplog.at_level(logging.ERROR, logger="src.llm.deepseek_provider"):
            with pytest.raises(RuntimeError):
                provider.chat([Message(role="user", content="hi")], [])
        # 异常日志不得包含完整 API key
        assert api_key not in caplog.text

    def test_openai_error_log_masks_api_key(self, caplog, monkeypatch):
        api_key = "sk-secret-redact-222"

        class FakeClient:
            @property
            def chat(self):
                class _Completions:
                    def create(self, **kwargs):
                        raise RuntimeError(f"rate limited, key={api_key}")
                return _Completions()

        monkeypatch.setattr("src.llm.openai_provider.OpenAI", lambda **kw: FakeClient())
        provider = OpenAIProvider(api_key=api_key)
        with caplog.at_level(logging.ERROR, logger="src.llm.openai_provider"):
            with pytest.raises(RuntimeError):
                provider.chat([Message(role="user", content="hi")], [])
        assert api_key not in caplog.text


class TestActionParserMixedResponse:
    def test_mixed_response_keeps_tool_call_and_logs_content(self, caplog):
        parser = ActionParser()
        tc = ToolCall(name="read_file", args={"path": "a.py"})
        response = ChatResponse(content="我先读取文件内容", tool_calls=[tc])

        with caplog.at_level(logging.WARNING):
            result = parser.parse(response)

        assert isinstance(result, ToolCall)
        assert result.name == "read_file"
        log_text = " ".join(r.message for r in caplog.records)
        assert "我先读取文件内容" in log_text
