import os
import stat
import tempfile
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
            if start is not None:
                if not os.path.exists(path):
                    # 文件不存在时按行区间写入无意义，明确报错而非静默全量写入
                    return ToolResult(status=ToolStatus.ERROR, error="文件不存在，不能按行区间写入")
                with open(path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                if start < 1:
                    return ToolResult(status=ToolStatus.ERROR, error="start_line 必须大于等于 1")
                if end is not None and end < 1:
                    return ToolResult(status=ToolStatus.ERROR, error="end_line 必须大于等于 1")
                if end is not None and end < start:
                    return ToolResult(status=ToolStatus.ERROR, error="end_line 不能小于 start_line")
                if start > len(lines):
                    return ToolResult(status=ToolStatus.ERROR, error=f"start_line 超出文件行数（共 {len(lines)} 行）")
                start_idx = start - 1
                end_idx = end if end is not None else start
                before = "".join(lines[:start_idx])
                after = "".join(lines[end_idx:])
                if not content.endswith("\n"):
                    content += "\n"
                self._atomic_write(path, before + content + after)
            else:
                self._atomic_write(path, content)
            return ToolResult(status=ToolStatus.SUCCESS, data=f"Written to {path}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))

    @staticmethod
    def _atomic_write(path: str, content: str) -> None:
        # 临时文件 + os.replace 原子替换：写入中途崩溃不会留下半截文件。
        # 临时文件与目标同目录，保证 os.replace 在同一文件系统内完成。
        parent = os.path.dirname(path) or "."
        fd, tmp_path = tempfile.mkstemp(dir=parent, suffix=".tmp", prefix=os.path.basename(path) + ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            # 覆盖已有文件时尽量保留原权限，避免替换后权限缩水
            if os.path.exists(path):
                try:
                    os.chmod(tmp_path, stat.S_IMODE(os.stat(path).st_mode))
                except OSError:
                    pass
            else:
                # 新建文件按常规 0666 & ~umask（如 022 -> 0644）设置权限，
                # mkstemp 固定 0600 会过严（属主外不可读）
                try:
                    os.chmod(tmp_path, 0o666 & ~_current_umask())
                except OSError:
                    pass
            os.replace(tmp_path, path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise


def _current_umask() -> int:
    # os.umask 只有设置接口，临时置 0 读取后立即恢复；
    # 短暂进程级窗口对单线程工具场景无实际影响
    old = os.umask(0)
    os.umask(old)
    return old
