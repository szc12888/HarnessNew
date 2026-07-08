import json
import os
import tempfile
from src.memory.store import MemoryStore


def _default_path():
    pkg_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(pkg_dir, "memory", "project.json")


class ProjectMemory(MemoryStore):
    def __init__(self, filepath: str | None = None):
        self._filepath = filepath or _default_path()
        self._data: dict = {}
        self._ensure_file()

    def _ensure_file(self):
        if os.path.exists(self._filepath):
            try:
                with open(self._filepath, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                self._data = {}
                self._flush()
        else:
            os.makedirs(os.path.dirname(self._filepath), exist_ok=True)
            self._flush()

    def _flush(self):
        os.makedirs(os.path.dirname(self._filepath), exist_ok=True)
        with open(self._filepath, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

    def save(self, key: str, value) -> None:
        self._data[key] = value
        self._flush()

    def load(self, key: str):
        return self._data.get(key)

    def list_keys(self) -> list[str]:
        return list(self._data.keys())

    def delete(self, key: str) -> None:
        self._data.pop(key, None)
        self._flush()