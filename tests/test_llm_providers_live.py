import pytest
from unittest.mock import patch, MagicMock
from src.core.types import Message
from src.llm.provider import ToolSchema
from src.llm.deepseek_provider import DeepSeekProvider
from src.llm.openai_provider import OpenAIProvider


def make_mock_openai_response(content="hello", tool_calls=None):
    mock = MagicMock()
    choice = MagicMock()
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls or []
    choice.message = msg
    mock.choices = [choice]
    return mock


class TestDeepSeekProvider:
    @patch("src.llm.deepseek_provider.OpenAI")
    def test_chat_text_response(self, mock_openai_class):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response("hello world")
        mock_openai_class.return_value = mock_client

        provider = DeepSeekProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="hi")], [])
        assert response.content == "hello world"
        assert response.tool_calls is None

    @patch("src.llm.deepseek_provider.OpenAI")
    def test_chat_with_tool_call(self, mock_openai_class):
        mock_tool_call = MagicMock()
        mock_tool_call.id = "call_1"
        mock_tool_call.function.name = "read_file"
        mock_tool_call.function.arguments = '{"path": "test.py"}'

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response(
            content="", tool_calls=[mock_tool_call]
        )
        mock_openai_class.return_value = mock_client

        provider = DeepSeekProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="read test.py")], [])
        assert response.tool_calls is not None
        assert response.tool_calls[0].name == "read_file"

    @patch("src.llm.deepseek_provider.OpenAI")
    def test_tool_schema_returns_empty(self, mock_openai_class):
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client

        provider = DeepSeekProvider(api_key="test-key")
        assert provider.tool_schema() == []


class TestOpenAIProvider:
    @patch("src.llm.openai_provider.OpenAI")
    def test_chat_text_response(self, mock_openai_class):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response("hello")
        mock_openai_class.return_value = mock_client

        provider = OpenAIProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="hi")], [])
        assert response.content == "hello"

    @patch("src.llm.openai_provider.OpenAI")
    def test_chat_with_tool_call(self, mock_openai_class):
        mock_tool_call = MagicMock()
        mock_tool_call.id = "call_1"
        mock_tool_call.function.name = "shell"
        mock_tool_call.function.arguments = '{"command": "echo hi"}'

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response(
            content="", tool_calls=[mock_tool_call]
        )
        mock_openai_class.return_value = mock_client

        provider = OpenAIProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="run echo")], [])
        assert response.tool_calls is not None
        assert response.tool_calls[0].name == "shell"

    @patch("src.llm.openai_provider.OpenAI")
    def test_tool_schema_returns_empty(self, mock_openai_class):
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client

        provider = OpenAIProvider(api_key="test-key")
        assert provider.tool_schema() == []