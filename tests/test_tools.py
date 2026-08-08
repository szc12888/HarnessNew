import os
import stat
import tempfile

import pytest

from src.core.types import ToolStatus
from src.tools.read_file import ReadFileTool
from src.tools.write_file import WriteFileTool
from src.tools.shell import ShellTool
from src.tools.run_test import RunTestTool


class TestReadFileTool:
    def test_read_entire_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("line1\nline2\nline3\n")
            path = f.name
        try:
            tool = ReadFileTool()
            result = tool.execute({"path": path})
            assert result.status == ToolStatus.SUCCESS
            assert "line1" in result.data
            assert "line2" in result.data
            assert "line3" in result.data
        finally:
            os.unlink(path)

    def test_read_line_range(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("line1\nline2\nline3\nline4\n")
            path = f.name
        try:
            tool = ReadFileTool()
            result = tool.execute({"path": path, "start_line": 2, "end_line": 3})
            assert result.status == ToolStatus.SUCCESS
            assert "line1" not in result.data
            assert "line2" in result.data
            assert "line3" in result.data
            assert "line4" not in result.data
        finally:
            os.unlink(path)

    def test_read_nonexistent_file(self):
        tool = ReadFileTool()
        result = tool.execute({"path": "/nonexistent/file.py"})
        assert result.status == ToolStatus.ERROR

    def test_read_negative_start_line(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("line1\nline2\n")
            path = f.name
        try:
            tool = ReadFileTool()
            result = tool.execute({"path": path, "start_line": -1})
            assert result.status == ToolStatus.ERROR
        finally:
            os.unlink(path)

    def test_read_negative_end_line(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("line1\nline2\n")
            path = f.name
        try:
            tool = ReadFileTool()
            result = tool.execute({"path": path, "end_line": -5})
            assert result.status == ToolStatus.ERROR
        finally:
            os.unlink(path)

    def test_read_end_before_start(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("line1\nline2\nline3\n")
            path = f.name
        try:
            tool = ReadFileTool()
            result = tool.execute({"path": path, "start_line": 3, "end_line": 2})
            assert result.status == ToolStatus.ERROR
        finally:
            os.unlink(path)

    def test_read_start_beyond_eof(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("line1\n")
            path = f.name
        try:
            tool = ReadFileTool()
            result = tool.execute({"path": path, "start_line": 100})
            assert result.status == ToolStatus.ERROR
        finally:
            os.unlink(path)


class TestWriteFileTool:
    def test_create_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "new.py")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "content": "print('hello')"})
            assert result.status == ToolStatus.SUCCESS
            with open(path, "r") as f:
                assert f.read() == "print('hello')"

    def test_overwrite_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.py")
            with open(path, "w") as f:
                f.write("old content")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "content": "new content"})
            assert result.status == ToolStatus.SUCCESS
            with open(path, "r") as f:
                assert f.read() == "new content"

    def test_replace_lines(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.py")
            with open(path, "w") as f:
                f.write("line1\nline2\nline3\n")
            tool = WriteFileTool()
            result = tool.execute({
                "path": path,
                "start_line": 2,
                "end_line": 2,
                "content": "new_line2",
            })
            assert result.status == ToolStatus.SUCCESS
            with open(path, "r") as f:
                content = f.read()
            assert "line1" in content
            assert "new_line2" in content
            assert "line3" in content

    def test_write_negative_start_line(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.py")
            with open(path, "w") as f:
                f.write("line1\nline2\n")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "start_line": -1, "content": "x"})
            assert result.status == ToolStatus.ERROR
            with open(path, "r") as f:
                assert f.read() == "line1\nline2\n"

    def test_write_negative_end_line(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.py")
            with open(path, "w") as f:
                f.write("line1\nline2\n")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "start_line": 1, "end_line": -1, "content": "x"})
            assert result.status == ToolStatus.ERROR
            with open(path, "r") as f:
                assert f.read() == "line1\nline2\n"

    def test_write_end_before_start(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.py")
            with open(path, "w") as f:
                f.write("line1\nline2\nline3\n")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "start_line": 3, "end_line": 2, "content": "x"})
            assert result.status == ToolStatus.ERROR
            with open(path, "r") as f:
                assert f.read() == "line1\nline2\nline3\n"

    def test_write_start_beyond_eof(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.py")
            with open(path, "w") as f:
                f.write("line1\n")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "start_line": 100, "content": "x"})
            assert result.status == ToolStatus.ERROR
            with open(path, "r") as f:
                assert f.read() == "line1\n"

    def test_write_start_line_file_not_exists(self):
        # 文件不存在时按行区间写入没有意义，必须明确报错而非静默全量写入
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "missing.py")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "start_line": 1, "content": "x"})
            assert result.status == ToolStatus.ERROR
            assert "行区间" in result.error
            assert not os.path.exists(path)

    def test_create_file_default_permissions(self):
        # POSIX 下新建文件权限应遵循常规 umask 语义（如 022 -> 0644），
        # 而非 mkstemp 默认的 0600；Windows 权限模型不同，跳过
        if os.name == "nt":
            pytest.skip("POSIX 专属权限断言")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "new.py")
            tool = WriteFileTool()
            result = tool.execute({"path": path, "content": "print(1)"})
            assert result.status == ToolStatus.SUCCESS
            old_umask = os.umask(0)
            os.umask(old_umask)
            expected = 0o666 & ~old_umask
            assert stat.S_IMODE(os.stat(path).st_mode) == expected


class TestShellTool:
    def test_simple_command(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "echo hello"})
        assert result.status == ToolStatus.SUCCESS
        assert "hello" in result.data

    def test_failing_command(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "exit 1"})
        assert result.status == ToolStatus.ERROR

    def test_command_with_cwd(self):
        tool = ShellTool(timeout=10)
        tmp = tempfile.gettempdir()
        cmd = "cd" if os.name == "nt" else "pwd"
        result = tool.execute({"command": cmd, "cwd": tmp})
        assert result.status == ToolStatus.SUCCESS
        assert tmp in result.data

    def test_timeout_capped_at_upper_limit(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "echo hi", "timeout": 999999})
        assert result.status == ToolStatus.SUCCESS
        assert "hi" in result.data

    def test_negative_timeout_falls_back_to_default(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "echo hi", "timeout": -5})
        assert result.status == ToolStatus.SUCCESS
        assert "hi" in result.data

    def test_zero_timeout_falls_back_to_default(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "echo hi", "timeout": 0})
        assert result.status == ToolStatus.SUCCESS
        assert "hi" in result.data

    def test_timeout_message_uses_actual_timeout(self):
        tool = ShellTool(timeout=10)
        cmd = 'python -c "import time; time.sleep(30)"'
        result = tool.execute({"command": cmd, "timeout": 1})
        assert result.status == ToolStatus.ERROR
        assert "1秒" in result.error

    def test_block_server_command(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "python -m http.server 8000"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_block_python3_http_server(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "python3 -m http.server 8000"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_block_py_http_server(self):
        # Windows 的 python 启动器命令 py 不得绕过
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "py -m http.server 8000"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_block_cd_prefix_http_server(self):
        # cd 前缀拼接不得绕过首 token 锚定
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "cd dist && python -m http.server 8000"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_no_false_positive_echo_python_http_server(self):
        # 仅 echo 输出该字符串不误伤
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "echo python3 -m http.server"})
        assert result.status == ToolStatus.SUCCESS

    def test_block_npm_start(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "npm start --port 3000"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_block_double_space_evasion_normalized(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "python  -m  http.server 8000"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_block_uppercase_command(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "SERVE dist"})
        assert result.status == ToolStatus.ERROR
        assert "阻塞" in result.error

    def test_no_false_positive_echo_serve(self):
        tool = ShellTool(timeout=10)
        result = tool.execute({"command": "echo serve test"})
        assert result.status == ToolStatus.SUCCESS

    def test_no_false_positive_npm_startx(self):
        import subprocess as sp
        from unittest import mock

        class FakeCompleted:
            returncode = 0
            stdout = "ok"
            stderr = ""

        tool = ShellTool(timeout=10)
        with mock.patch("subprocess.run", return_value=FakeCompleted()) as fake_run:
            result = tool.execute({"command": "npm startx"})
        assert result.status == ToolStatus.SUCCESS
        assert fake_run.called, "npm startx 不应被阻塞逻辑拦截"


class TestRunTestTool:
    def test_run_pytest_pass(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = os.path.join(tmpdir, "test_sample.py")
            with open(test_file, "w") as f:
                f.write("def test_pass(): assert 1 == 1\n")
            tool = RunTestTool()
            result = tool.execute({"command": f"pytest {test_file} -v --rootdir={tmpdir}"})
            assert result.status == ToolStatus.SUCCESS

    def test_run_pytest_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = os.path.join(tmpdir, "test_sample.py")
            with open(test_file, "w") as f:
                f.write("def test_fail(): assert 1 == 2\n")
            tool = RunTestTool()
            result = tool.execute({"command": f"pytest {test_file} -v --rootdir={tmpdir}"})
            assert result.status == ToolStatus.ERROR

    def test_timeout_capped_at_upper_limit(self):
        tool = RunTestTool()
        result = tool.execute({"command": "echo ok", "timeout": 999999})
        assert result.status == ToolStatus.SUCCESS
        assert "ok" in result.data

    def test_negative_timeout_falls_back_to_default(self):
        tool = RunTestTool()
        result = tool.execute({"command": "echo ok", "timeout": -5})
        assert result.status == ToolStatus.SUCCESS
        assert "ok" in result.data

    def test_zero_timeout_falls_back_to_default(self):
        tool = RunTestTool()
        result = tool.execute({"command": "echo ok", "timeout": 0})
        assert result.status == ToolStatus.SUCCESS
        assert "ok" in result.data

    def test_timeout_message_reflects_configured_timeout(self):
        tool = RunTestTool()
        cmd = 'python -c "import time; time.sleep(30)"'
        result = tool.execute({"command": cmd, "timeout": 1})
        assert result.status == ToolStatus.ERROR
        assert "after 1s" in result.error