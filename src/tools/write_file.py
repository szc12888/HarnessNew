import os
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class WriteFileTool(Tool):
    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return "Create or overwrite a file, or replace lines in an existing file by start_line/end_line."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to write"},
                "content": {"type": "string", "description": "Content to write"},
                "start_line": {"type": "integer", "description": "Start line to replace (1-indexed, optional)"},
                "end_line": {"type": "integer", "description": "End line to replace (1-indexed, inclusive, optional)"},
            },
            "required": ["path", "content"],
        }

    def execute(self, params: dict) -> ToolResult:
        path = params["path"]
        content = params["content"]
        start = params.get("start_line")
        end = params.get("end_line")
        try:
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            if start is not None and os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                start_idx = max(0, start - 1)
                end_idx = end if end is not None else start
                before = lines[:start_idx]
                after = lines[end_idx:]
                if not content.endswith("\n"):
                    content += "\n"
                new_lines = before + [content] + after
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(new_lines)
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
            return ToolResult(status=ToolStatus.SUCCESS, data=f"Written to {path}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))