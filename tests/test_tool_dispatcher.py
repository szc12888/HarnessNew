from src.core.types import ToolCall, ToolResult, ToolStatus
from src.tools.base import Tool
from src.tools.dispatcher import ToolDispatcher


class MockTool(Tool):
    @property
    def name(self) -> str:
        return "mock_tool"

    @property
    def description(self) -> str:
        return "A mock tool for testing"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {"arg1": {"type": "string"}}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.SUCCESS, data=f"executed with {params}")


class FailingTool(Tool):
    @property
    def name(self) -> str:
        return "failing"

    @property
    def description(self) -> str:
        return "Always fails"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.ERROR, error="intentional failure")


class RaisingTool(Tool):
    @property
    def name(self) -> str:
        return "raising"

    @property
    def description(self) -> str:
        return "Always raises"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, params: dict) -> ToolResult:
        raise RuntimeError("boom")


def test_register_and_dispatch():
    dispatcher = ToolDispatcher()
    dispatcher.register(MockTool())
    result = dispatcher.dispatch(ToolCall(name="mock_tool", args={"arg1": "hello"}))
    assert result.status == ToolStatus.SUCCESS
    assert "hello" in result.data


def test_dispatch_unknown_tool():
    dispatcher = ToolDispatcher()
    result = dispatcher.dispatch(ToolCall(name="nonexistent", args={}))
    assert result.status == ToolStatus.ERROR
    assert "unknown" in result.error.lower()


def test_dispatch_execution_error():
    dispatcher = ToolDispatcher()
    dispatcher.register(FailingTool())
    result = dispatcher.dispatch(ToolCall(name="failing", args={}))
    assert result.status == ToolStatus.ERROR
    assert result.error == "intentional failure"


def test_list_tools():
    dispatcher = ToolDispatcher()
    dispatcher.register(MockTool())
    dispatcher.register(FailingTool())
    tools = dispatcher.list_tools()
    assert len(tools) == 2


def test_register_duplicate_tool_overwrites():
    dispatcher = ToolDispatcher()
    dispatcher.register(MockTool())
    dispatcher.register(MockTool())
    assert len(dispatcher.list_tools()) == 1


def test_dispatch_unexpected_exception():
    dispatcher = ToolDispatcher()
    dispatcher.register(RaisingTool())
    result = dispatcher.dispatch(ToolCall(name="raising", args={}))
    assert result.status == ToolStatus.ERROR
    assert "boom" in result.error