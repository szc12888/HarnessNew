import os
import tempfile
from src.core.types import ToolStatus
from src.memory.project_memory import ProjectMemory
from src.tools.save_memory import SaveMemoryTool


class TestSaveMemoryTool:
    def test_save_memory_success(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = ProjectMemory(os.path.join(tmpdir, "mem.json"))
            tool = SaveMemoryTool(mem)
            result = tool.execute({"key": "convention", "value": "use snake_case"})
            assert result.status == ToolStatus.SUCCESS
            assert "convention" in result.data

    def test_save_memory_persists_and_retrievable(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "mem.json")
            mem = ProjectMemory(path)
            tool = SaveMemoryTool(mem)
            tool.execute({"key": "tech_stack", "value": "python+flask"})
            loaded = mem.load("tech_stack")
            assert loaded == "python+flask"

    def test_save_memory_missing_key_param(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = ProjectMemory(os.path.join(tmpdir, "mem.json"))
            tool = SaveMemoryTool(mem)
            result = tool.execute({"value": "no key"})
            assert result.status == ToolStatus.ERROR

    def test_save_memory_empty_key_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = ProjectMemory(os.path.join(tmpdir, "mem.json"))
            tool = SaveMemoryTool(mem)
            result = tool.execute({"key": "", "value": "x"})
            assert result.status == ToolStatus.ERROR

    def test_save_memory_overlong_key_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = ProjectMemory(os.path.join(tmpdir, "mem.json"))
            tool = SaveMemoryTool(mem)
            result = tool.execute({"key": "k" * 129, "value": "x"})
            assert result.status == ToolStatus.ERROR

    def test_save_memory_control_char_key_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = ProjectMemory(os.path.join(tmpdir, "mem.json"))
            tool = SaveMemoryTool(mem)
            result = tool.execute({"key": "bad\x00key", "value": "x"})
            assert result.status == ToolStatus.ERROR
