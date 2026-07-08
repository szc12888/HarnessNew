import pytest

from src.core.types import ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.llm.mock_provider import MockProvider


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


def test_mock_provider_returns_preset_mock_responses():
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

    result3 = provider.chat([], [])
    assert result3.content == ""
    assert result3.tool_calls is None


def test_mock_provider_returns_empty_for_no_mock_responses():
    provider = MockProvider(mock_responses=[])
    result = provider.chat([], [])
    assert result.content == ""
    assert result.tool_calls is None


def test_mock_provider_tool_schema():
    provider = MockProvider(mock_responses=[])
    assert provider.tool_schema() == []