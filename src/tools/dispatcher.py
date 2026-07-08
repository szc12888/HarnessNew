from src.core.types import ToolCall, ToolResult, ToolStatus
from src.tools.base import Tool


class ToolDispatcher:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def dispatch(self, call: ToolCall) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"Unknown tool: {call.name}",
            )
        try:
            return tool.execute(call.args)
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=str(e),
            )

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())