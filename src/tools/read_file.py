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
            if end is not None and end < 1:
                return ToolResult(status=ToolStatus.ERROR, error="end_line 必须大于等于 1")
            if start is not None:
                if start < 1:
                    return ToolResult(status=ToolStatus.ERROR, error="start_line 必须大于等于 1")
                if end is not None and end < start:
                    return ToolResult(status=ToolStatus.ERROR, error="end_line 不能小于 start_line")
                if start > len(lines):
                    return ToolResult(status=ToolStatus.ERROR, error=f"start_line 超出文件行数（共 {len(lines)} 行）")
                start_idx = start - 1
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