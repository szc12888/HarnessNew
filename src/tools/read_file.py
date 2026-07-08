import os
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class ReadFileTool(Tool):
    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return "Read a file. Supports optional start_line and end_line for partial reads."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to read"},
                "start_line": {"type": "integer", "description": "Start line (1-indexed, optional)"},
                "end_line": {"type": "integer", "description": "End line (1-indexed, inclusive, optional)"},
            },
            "required": ["path"],
        }

    def execute(self, params: dict) -> ToolResult:
        path = params["path"]
        start = params.get("start_line")
        end = params.get("end_line")
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if start is not None:
                start_idx = max(0, start - 1)
                end_idx = end if end is not None else len(lines)
                lines = lines[start_idx:end_idx]
            content = "".join(lines)
            return ToolResult(status=ToolStatus.SUCCESS, data=content)
        except FileNotFoundError:
            return ToolResult(status=ToolStatus.ERROR, error=f"File not found: {path}")
        except PermissionError:
            return ToolResult(status=ToolStatus.ERROR, error=f"Permission denied: {path}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))