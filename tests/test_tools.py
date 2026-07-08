import os
import tempfile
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