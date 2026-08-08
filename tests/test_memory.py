import tempfile
import os
import json
import logging
import pytest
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


def test_session_memory_history_truncated_on_save():
    mem = SessionMemory(max_entries=3)
    mem.save("history", [{"role": "user", "content": str(i)} for i in range(10)])
    loaded = mem.load("history")
    assert len(loaded) == 3
    assert [e["content"] for e in loaded] == ["7", "8", "9"]


def test_session_memory_history_truncated_across_appends():
    mem = SessionMemory(max_entries=2)
    mem.save("history", [{"role": "user", "content": "a"}])
    mem.save("history", [{"role": "user", "content": "b"}, {"role": "user", "content": "c"}])
    assert [e["content"] for e in mem.load("history")] == ["b", "c"]


def test_session_memory_default_max_entries_applies():
    mem = SessionMemory()
    mem.save("history", [{"role": "user", "content": str(i)} for i in range(250)])
    assert len(mem.load("history")) == 200


def test_session_memory_non_history_key_unlimited():
    mem = SessionMemory(max_entries=1)
    big = list(range(100))
    mem.save("notes", big)
    assert len(mem.load("notes")) == 100


def test_session_memory_max_entries_zero_means_unlimited():
    mem = SessionMemory(max_entries=0)
    mem.save("history", [{"role": "user", "content": str(i)} for i in range(50)])
    assert len(mem.load("history")) == 50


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


def test_project_memory_corrupt_json_backed_up_not_overwritten():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{ not valid json !!!")
        mem = ProjectMemory(path)
        # 实例化不崩，且不把坏文件静默覆盖
        assert mem.list_keys() == []
        # 原坏内容被备份
        backups = [n for n in os.listdir(tmpdir) if n.startswith("memory.json.corrupt-")]
        assert len(backups) == 1
        with open(os.path.join(tmpdir, backups[0]), "r", encoding="utf-8") as f:
            assert f.read() == "{ not valid json !!!"
        # 新文件重建为空 dict
        with open(path, "r", encoding="utf-8") as f:
            assert json.load(f) == {}


def test_project_memory_corrupt_json_logs_warning(caplog):
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("garbage")
        with caplog.at_level(logging.WARNING, logger="src.memory.project_memory"):
            ProjectMemory(path)
        assert "corrupt" in caplog.text


def test_project_memory_invalid_utf8_bytes_backed_up():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        with open(path, "wb") as f:
            f.write(b"\xff\xfe\x00\x01")
        mem = ProjectMemory(path)
        assert mem.list_keys() == []
        backups = [n for n in os.listdir(tmpdir) if n.startswith("memory.json.corrupt-")]
        assert len(backups) == 1


def test_project_memory_atomic_flush_no_tmp_left():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        mem.save("a", {"nested": [1, 2, 3]})
        mem.save("b", "x")
        mem.delete("a")
        assert not os.path.exists(path + ".tmp")
        assert os.listdir(tmpdir) == ["memory.json"]
        mem2 = ProjectMemory(path)
        assert mem2.load("b") == "x"
        assert mem2.load("a") is None


def test_project_memory_empty_key_kept_as_storage():
    # 存储层保持存储职责：空 key 允许存取；合法性校验由上层工具负责
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        mem.save("", "value")
        assert mem.load("") == "value"
        assert "" in mem.list_keys()


def test_project_memory_backup_failure_raises_and_keeps_original(monkeypatch, tmp_path):
    import src.memory.project_memory as pm

    path = str(tmp_path / "memory.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{ bad json")

    def failing_copy2(src, dst):
        raise OSError("磁盘已满")

    monkeypatch.setattr(pm.shutil, "copy2", failing_copy2)
    with pytest.raises(OSError, match="备份失败"):
        ProjectMemory(path)
    # 备份失败时中止初始化，原文件保持原样待人工处理
    with open(path, "r", encoding="utf-8") as f:
        assert f.read() == "{ bad json"


def test_project_memory_non_dict_json_backed_up_and_rebuilt(tmp_path):
    path = str(tmp_path / "memory.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write("[1, 2, 3]")
    mem = ProjectMemory(path)
    # 合法 JSON 但顶层不是对象：不崩溃，按损坏处理
    assert mem.list_keys() == []
    backups = [n for n in os.listdir(tmp_path) if n.startswith("memory.json.corrupt-")]
    assert len(backups) == 1
    with open(path, "r", encoding="utf-8") as f:
        assert json.load(f) == {}
    # 重建后 save 可用
    mem.save("k", "v")
    assert mem.load("k") == "v"


def test_project_memory_corrupt_backups_rotated(tmp_path):
    path = str(tmp_path / "memory.json")
    for i in range(7):
        backup = f"{path}.corrupt-2026010{i}-000000"
        with open(backup, "w", encoding="utf-8") as f:
            f.write("old")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{ bad")
    ProjectMemory(path)
    backups = [n for n in os.listdir(tmp_path) if n.startswith("memory.json.corrupt-")]
    assert len(backups) <= 5
    # 最旧的两份应按轮转策略被删除
    assert "memory.json.corrupt-20260100-000000" not in backups
    assert "memory.json.corrupt-20260101-000000" not in backups


def test_project_memory_flush_cleanup_failure_does_not_mask_original(monkeypatch, tmp_path):
    import src.memory.project_memory as pm

    path = str(tmp_path / "memory.json")

    def failing_replace(src, dst):
        raise OSError("replace 失败")

    def failing_remove(p):
        raise OSError("remove 失败")

    monkeypatch.setattr(pm.os, "replace", failing_replace)
    monkeypatch.setattr(pm.os, "remove", failing_remove)
    # 即使清理临时文件也失败，仍须抛出原始（replace 的）异常
    with pytest.raises(OSError, match="replace 失败"):
        ProjectMemory(path)
