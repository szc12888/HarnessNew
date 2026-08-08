import re
import subprocess
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


# 阻塞命令检测：锚定命令首 token + 词边界，消除 "echo serve test" 误伤与双空格绕过；
# 可选 cd 前缀防 "cd dist && python -m http.server" 变体；python3/py 启动器同样覆盖
_BLOCKING_PATTERNS = re.compile(
    r"^\s*(?:cd\s+\S+\s*&&\s+)?(?:"
    r"serve\b|uvicorn\b|flask\s+run\b|node\s+server\b|"
    r"npm\s+(?:start|run\s+dev)\b|manage\.py\s+runserver\b|"
    r"python(?:3)?\s+-m\s+http(?:\.server)?\b|py\s+-m\s+http(?:\.server)?\b|http\.server\b"
    r")"
)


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
        if timeout is None:
            timeout = self._timeout
        try:
            # 钳制上限，防止 LLM 传入超大 timeout 让阻塞保护失效；
            # 负数/零回退默认值，避免 subprocess 报晦涩错误或立即超时
            timeout = min(int(timeout), 300)
            if timeout <= 0:
                timeout = self._timeout
        except (TypeError, ValueError):
            timeout = self._timeout

        # 归一化空白后匹配命令首 token，防止大小写/双空格绕过，且不误伤 "echo serve test"
        normalized = re.sub(r"\s+", " ", command.strip()).lower()
        match = _BLOCKING_PATTERNS.match(normalized)
        if match:
            matched = match.group(0).strip()
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"检测到阻塞命令（{matched}），请提示用户手动运行: {command}",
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