import tempfile
import os
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory


def test_session_memory_save_and_load():
    mem = SessionMemory()
    mem.save("key1", "value1")
    assert mem.load("key1") == "value1"


def test_session_memory_list_keys():
    mem = SessionMemory()
    mem.save("a", 1)
    mem.save("b", 2)
    keys = mem.list_keys()
    assert "a" in keys
    assert "b" in keys


def test_session_memory_delete():
    mem = SessionMemory()
    mem.save("key1", "value1")
    mem.delete("key1")
    assert mem.load("key1") is None


def test_session_memory_load_missing():
    mem = SessionMemory()
    assert mem.load("nonexistent") is None


def test_session_memory_history_append():
    mem = SessionMemory()
    history = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
    ]
    mem.save("history", history)
    loaded = mem.load("history")
    assert len(loaded) == 2
    mem.save("history", history + [{"role": "user", "content": "bye"}])
    loaded = mem.load("history")
    assert len(loaded) == 3


def test_project_memory_persists():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        mem.save("convention", "use snake_case")
        assert mem.load("convention") == "use snake_case"
        assert os.path.exists(path)
        # Verify data survives re-instantiation
        mem2 = ProjectMemory(path)
        assert mem2.load("convention") == "use snake_case"


def test_project_memory_list_keys():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        mem.save("a", 1)
        mem.save("b", 2)
        assert set(mem.list_keys()) == {"a", "b"}


def test_project_memory_delete():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        mem.save("key1", "value1")
        mem.delete("key1")
        assert mem.load("key1") is None


def test_project_memory_load_missing():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        assert mem.load("nonexistent") is None