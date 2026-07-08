import os
from src.core.types import ToolCall, GuardResult


class Guardrail:
    def __init__(self, workspace: str, blacklist: list[str], confirm_list: list[str]):
        self._workspace = os.path.abspath(workspace)
        self._blacklist = blacklist
        self._confirm_list = confirm_list

    def check(self, call: ToolCall) -> GuardResult:
        if call.name == "shell":
            return self._check_shell(call)
        if call.name in ("write_file", "read_file"):
            return self._check_file_path(call)
        return GuardResult.PASS

    def _check_shell(self, call: ToolCall) -> GuardResult:
        command = call.args.get("command", "")
        for pattern in self._blacklist:
            if pattern in command:
                return GuardResult.BLOCK
        for pattern in self._confirm_list:
            if pattern in command:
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
        return GuardResult.PASS