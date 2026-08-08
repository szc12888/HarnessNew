import os

import pytest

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


def test_blacklist_case_insensitive():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="shell", args={"command": "RM -RF /"}))
    assert result == GuardResult.BLOCK


def test_blacklist_whitespace_collapsed():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "rm  -rf /"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "rm\t-rf /"})) == GuardResult.BLOCK


def test_blacklist_rm_option_variants():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "rm -fr /"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "rm -r -f /"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "rm --recursive --force /"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "rm file.txt"})) == GuardResult.PASS


def test_blacklist_drop_table_case_insensitive():
    guard = Guardrail(workspace="/tmp", blacklist=["DROP TABLE"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "drop table users"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "DROP TABLE users"})) == GuardResult.BLOCK


def test_blacklist_git_push_force_variants():
    guard = Guardrail(workspace="/tmp", blacklist=["git push --force"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "git push -f"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "git push --force"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "git push origin main -f"})) == GuardResult.BLOCK


def test_blacklist_chmod_777():
    guard = Guardrail(workspace="/tmp", blacklist=["chmod 777"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "chmod 777 /etc/passwd"})) == GuardResult.BLOCK


def test_blacklist_chmod_777_variants():
    # 前导零 / 更长权限位（setuid 更危险）不得绕过 777 黑名单
    guard = Guardrail(workspace="/tmp", blacklist=["chmod 777"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "chmod 0777 /etc/passwd"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "chmod 7777 /etc/passwd"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "chmod 1777 /etc/passwd"})) == GuardResult.BLOCK
    # 正常权限位不受影响
    assert guard.check(ToolCall(name="shell", args={"command": "chmod 700 file"})) == GuardResult.PASS
    assert guard.check(ToolCall(name="shell", args={"command": "chmod 755 file"})) == GuardResult.PASS


def test_blacklist_dev_sda():
    guard = Guardrail(workspace="/tmp", blacklist=["> /dev/sda"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "echo x > /dev/sda"})) == GuardResult.BLOCK


def test_blacklist_dev_sda_partition_suffix():
    # 分区号后缀（sda1/sdb2 等）不得绕过 /dev/sda 黑名单
    guard = Guardrail(workspace="/tmp", blacklist=["> /dev/sda"], confirm_list=[])
    assert guard.check(ToolCall(name="shell", args={"command": "echo x > /dev/sda1"})) == GuardResult.BLOCK
    assert guard.check(ToolCall(name="shell", args={"command": "echo x > /dev/sdb2"})) == GuardResult.BLOCK


def test_symlink_escape_blocked(tmp_path):
    # workspace 内 symlink 指向外部文件时必须 BLOCK；
    # Windows 无开发者模式/权限时跳过
    secret = tmp_path / "secret.txt"
    secret.write_text("secret")
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("outside")
    evil = tmp_path / "evil"
    try:
        os.symlink(outside, evil)
    except OSError:
        pytest.skip("无权限创建 symlink，跳过")
    guard = Guardrail(workspace=str(tmp_path), blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="read_file", args={"path": "evil"}))
    assert result == GuardResult.BLOCK
    # symlink 指向 workspace 内部文件仍放行
    inside = tmp_path / "inside.txt"
    inside.write_text("inside")
    ok_link = tmp_path / "ok_link"
    try:
        os.symlink(inside, ok_link)
    except OSError:
        pytest.skip("无权限创建 symlink，跳过")
    assert guard.check(ToolCall(name="read_file", args={"path": "ok_link"})) == GuardResult.PASS


def test_word_boundary_no_false_positive_echo_serve():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=["serve "])
    assert guard.check(ToolCall(name="shell", args={"command": "echo serve test"})) == GuardResult.PASS
    assert guard.check(ToolCall(name="shell", args={"command": "serve test.py"})) == GuardResult.NEED_CONFIRM


def test_word_boundary_no_false_positive_npm_startx():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=["npm start"])
    assert guard.check(ToolCall(name="shell", args={"command": "npm startx"})) == GuardResult.PASS
    assert guard.check(ToolCall(name="shell", args={"command": "npm start --port 3000"})) == GuardResult.NEED_CONFIRM


def test_run_test_dangerous_command_blocked():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="run_test", args={"command": "rm -rf /"}))
    assert result == GuardResult.BLOCK


def test_run_test_confirm_command_needs_confirm():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=["pip install"])
    result = guard.check(ToolCall(name="run_test", args={"command": "pip install requests"}))
    assert result == GuardResult.NEED_CONFIRM