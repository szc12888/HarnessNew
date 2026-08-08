import os
import re
from src.core.types import ToolCall, GuardResult


class Guardrail:
    # 黑名单配置项 -> token 级正则。命令会先小写并折叠空白后再匹配，
    # 因此这里统一用小写 key；\b 词边界防止 "npm start" 误伤 "npm startx" 等。
    _BLACKLIST_REGEX: dict[str, str] = {
        "rm -rf": r"\brm\s+(?:-{1,2}[a-z]*[rf][a-z-]*\s+)+\S+",
        "drop table": r"\bdrop\s+table\b",
        "git push --force": r"\bgit\s+push\b\s+.*-{1,2}f(?:orce)?\b",
        # 0*[0-7]* 覆盖前导零（0777）与更长权限位（1777/7777 含 setuid），
        # 同时不误伤 700/755 等正常权限位
        "chmod 777": r"\bchmod\s+0*[0-7]*777\b",
        # [a-z]\d* 覆盖分区后缀（/dev/sda1、/dev/sdb2），词边界兜底防止截断误匹配
        "> /dev/sda": r">\s*/dev/sd[a-z]\d*\b",
    }

    # 确认列表配置项 -> token 级正则，同样小写 + 词边界
    _CONFIRM_REGEX: dict[str, str] = {
        "git push": r"\bgit\s+push\b",
        "npm publish": r"\bnpm\s+publish\b",
        "docker push": r"\bdocker\s+push\b",
        "pip install": r"\bpip\s+install\b",
    }

    def __init__(self, workspace: str, blacklist: list[str], confirm_list: list[str]):
        self._workspace = os.path.abspath(workspace)
        self._blacklist = blacklist
        self._confirm_list = confirm_list

    def check(self, call: ToolCall) -> GuardResult:
        if call.name in ("shell", "run_test"):
            return self._check_shell(call)
        if call.name in ("write_file", "read_file"):
            return self._check_file_path(call)
        return GuardResult.PASS

    def _normalize(self, command: str) -> str:
        # 小写折叠 + 连续空白折叠为单个空格，封死大小写/双空格/制表符绕过
        return re.sub(r"\s+", " ", command.lower()).strip()

    def _regex_for(self, pattern: str, table: dict[str, str]) -> re.Pattern:
        regex = table.get(pattern.lower())
        if regex is None:
            # 配置中未收录的模式走保守回退：转义 + 折叠空白。
            # 单 token 视为命令名，锚定命令开头，避免误伤参数中的同名子串；
            # 多 token 用词边界包裹。
            parts = pattern.lower().split()
            if len(parts) == 1:
                regex = r"^\b" + re.escape(parts[0]) + r"\b"
            else:
                regex = r"\b" + r"\s+".join(re.escape(p) for p in parts) + r"\b"
        return re.compile(regex)

    def _check_shell(self, call: ToolCall) -> GuardResult:
        command = call.args.get("command", "") or ""
        normalized = self._normalize(command)
        for pattern in self._blacklist:
            if self._regex_for(pattern, self._BLACKLIST_REGEX).search(normalized):
                return GuardResult.BLOCK
        for pattern in self._confirm_list:
            if self._regex_for(pattern, self._CONFIRM_REGEX).search(normalized):
                return GuardResult.NEED_CONFIRM
        return GuardResult.PASS

    def _check_file_path(self, call: ToolCall) -> GuardResult:
        path = call.args.get("path", "")
        if not path:
            return GuardResult.PASS
        abs_path = os.path.abspath(os.path.join(self._workspace, path))
        workspace_normalized = self._workspace.rstrip(os.sep) + os.sep
        if not abs_path.startswith(workspace_normalized) and abs_path != self._workspace.rstrip(os.sep):
            return GuardResult.BLOCK
        # symlink/junction 二次校验：workspace 内符号链接可指向外部文件，
        # 仅前缀校验会被绕过；realpath 解析后再次检查是否仍在 workspace 内
        real_path = self._resolve_realpath(abs_path)
        if not real_path.startswith(workspace_normalized) and real_path != self._workspace.rstrip(os.sep):
            return GuardResult.BLOCK
        return GuardResult.PASS

    @staticmethod
    def _resolve_realpath(path: str) -> str:
        # 已存在的路径直接解析 realpath；尚不存在（新建文件）则回溯到
        # 最近存在的父目录解析其 realpath 并拼回剩余路径段，
        # 既覆盖"目录为符号链接"的新建场景，又避免对不存在路径解析报错
        probe = os.path.normpath(path)
        suffix = ""
        while not os.path.exists(probe):
            parent = os.path.dirname(probe)
            if parent == probe:
                return path
            name = os.path.basename(probe)
            suffix = os.path.join(name, suffix) if suffix else name
            probe = parent
        resolved = os.path.realpath(probe)
        return os.path.join(resolved, suffix) if suffix else resolved
