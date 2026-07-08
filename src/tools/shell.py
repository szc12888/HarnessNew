import subprocess
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class ShellTool(Tool):
    def __init__(self, timeout: int = 30):
        self._timeout = timeout

    @property
    def name(self) -> str:
        return "shell"

    @property
    def description(self) -> str:
        return "Execute a shell command with optional timeout and working directory."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "cwd": {"type": "string", "description": "Working directory (optional)"},
                "timeout": {"type": "integer", "description": "Timeout in seconds (optional)"},
            },
            "required": ["command"],
        }

    def execute(self, params: dict) -> ToolResult:
        command = params["command"]
        cwd = params.get("cwd", ".")
        timeout = params.get("timeout", self._timeout)

        blocking_keywords = ["http.server", "npm start", "npm run dev", "python -m http", "flask run",
                             "uvicorn ", "manage.py runserver", "node server", "serve "]
        for kw in blocking_keywords:
            if kw in command:
                return ToolResult(
                    status=ToolStatus.ERROR,
                    error=f"检测到阻塞命令（{kw}），请提示用户手动运行: {command}",
                )

        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = result.stdout
            if result.stderr:
                output += "\n[stderr]\n" + result.stderr
            if result.returncode == 0:
                return ToolResult(status=ToolStatus.SUCCESS, data=output)
            return ToolResult(status=ToolStatus.ERROR, error=output)
        except subprocess.TimeoutExpired:
            return ToolResult(status=ToolStatus.ERROR, error=f"命令超时（{timeout}秒），可能是个阻塞命令。请提示用户手动运行: {command}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))