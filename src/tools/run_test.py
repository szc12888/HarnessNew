import subprocess
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class RunTestTool(Tool):
    @property
    def name(self) -> str:
        return "run_test"

    @property
    def description(self) -> str:
        return "Run a test command (e.g., pytest) and capture output."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Test command to run"},
                "cwd": {"type": "string", "description": "Working directory (optional)"},
                "timeout": {"type": "integer", "description": "Timeout in seconds (optional)"},
            },
            "required": ["command"],
        }

    def execute(self, params: dict) -> ToolResult:
        command = params["command"]
        cwd = params.get("cwd", ".")
        timeout = params.get("timeout", 120)
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = result.stdout + result.stderr
            if result.returncode == 0:
                return ToolResult(status=ToolStatus.SUCCESS, data=output)
            return ToolResult(status=ToolStatus.ERROR, error=output)
        except subprocess.TimeoutExpired:
            return ToolResult(status=ToolStatus.ERROR, error=f"Command timed out after 120s")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))