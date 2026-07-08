from src.core.types import ToolCall, GuardResult
from src.guardrail.guardrail import Guardrail


def test_shell_blacklist_blocks():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="shell", args={"command": "rm -rf /"}))
    assert result == GuardResult.BLOCK


def test_shell_confirm_list_needs_confirm():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=["git push"])
    result = guard.check(ToolCall(name="shell", args={"command": "git push origin main"}))
    assert result == GuardResult.NEED_CONFIRM


def test_safe_shell_passes():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="shell", args={"command": "ls -la"}))
    assert result == GuardResult.PASS


def test_blacklist_takes_priority_over_confirm():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=["rm -rf"])
    result = guard.check(ToolCall(name="shell", args={"command": "rm -rf /"}))
    assert result == GuardResult.BLOCK


def test_write_file_inside_workspace_passes():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "/tmp/ws/file.py"}))
    assert result == GuardResult.PASS


def test_write_file_outside_workspace_blocks():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "/etc/passwd"}))
    assert result == GuardResult.BLOCK


def test_relative_path_resolves_to_workspace():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "subdir/file.py"}))
    assert result == GuardResult.PASS


def test_read_file_inside_workspace_passes():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="read_file", args={"path": "file.py"}))
    assert result == GuardResult.PASS


def test_read_file_outside_workspace_blocks():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="read_file", args={"path": "/etc/passwd"}))
    assert result == GuardResult.BLOCK


def test_non_file_tools_pass():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="run_test", args={"command": "pytest"}))
    assert result == GuardResult.PASS


def test_path_traversal_with_dotdot_blocked():
    import os
    ws = os.path.join(os.path.abspath("/tmp"), "ws")
    guard = Guardrail(workspace=ws, blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "../../../etc/passwd"}))
    assert result == GuardResult.BLOCK