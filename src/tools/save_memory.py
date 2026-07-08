from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool
from src.memory.store import MemoryStore


class SaveMemoryTool(Tool):
    def __init__(self, project_memory: MemoryStore):
        self._memory = project_memory

    @property
    def name(self) -> str:
        return "save_memory"

    @property
    def description(self) -> str:
        return "Save a key-value pair to project memory. Use this to remember project conventions, decisions, or preferences for future sessions."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Memory key (e.g. 'convention', 'tech_stack', 'decision')"},
                "value": {"type": "string", "description": "Memory value to remember"},
            },
            "required": ["key", "value"],
        }

    def execute(self, params: dict) -> ToolResult:
        try:
            self._memory.save(params["key"], params["value"])
            return ToolResult(status=ToolStatus.SUCCESS, data=f"Saved: {params['key']}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))