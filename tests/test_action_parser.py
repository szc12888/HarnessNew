from src.core.types import ToolCall, Message
from src.llm.provider import ChatResponse
from src.llm.parser import ActionParser


def test_parse_text_response():
    parser = ActionParser()
    response = ChatResponse(content="hello world")
    result = parser.parse(response)
    assert isinstance(result, Message)
    assert result.role == "assistant"
    assert result.content == "hello world"


def test_parse_tool_call():
    parser = ActionParser()
    tc = ToolCall(name="read_file", args={"path": "test.py"})
    response = ChatResponse(content="", tool_calls=[tc])
    result = parser.parse(response)
    assert isinstance(result, ToolCall)
    assert result.name == "read_file"
    assert result.args == {"path": "test.py"}


def test_parse_empty_response():
    parser = ActionParser()
    response = ChatResponse(content="", tool_calls=[])
    result = parser.parse(response)
    assert isinstance(result, Message)
    assert result.role == "assistant"
    assert result.content == ""


def test_parse_multiple_tool_calls_returns_first():
    parser = ActionParser()
    tc1 = ToolCall(name="read_file", args={"path": "a.py"})
    tc2 = ToolCall(name="write_file", args={"path": "b.py", "content": "x"})
    response = ChatResponse(content="", tool_calls=[tc1, tc2])
    result = parser.parse(response)
    assert isinstance(result, ToolCall)
    assert result.name == "read_file"
    assert result.args == {"path": "a.py"}


def test_parse_response_with_none_tool_calls():
    parser = ActionParser()
    response = ChatResponse(content="hello", tool_calls=None)
    result = parser.parse(response)
    assert isinstance(result, Message)
    assert result.role == "assistant"
    assert result.content == "hello"