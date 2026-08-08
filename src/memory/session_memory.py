from src.memory.store import MemoryStore

HISTORY_KEY = "history"


class SessionMemory(MemoryStore):
    def __init__(self, max_entries: int = 200):
        self._max_entries = max_entries
        self._data: dict = {}

    def save(self, key: str, value) -> None:
        self._data[key] = value
        if (
            key == HISTORY_KEY
            and isinstance(value, list)
            and self._max_entries > 0
        ):
            # history 以单个 list 存在，保留最近 N 条，避免无限膨胀
            self._data[key] = value[-self._max_entries:]

    def load(self, key: str):
        return self._data.get(key)

    def list_keys(self) -> list[str]:
        return list(self._data.keys())

    def delete(self, key: str) -> None:
        self._data.pop(key, None)
