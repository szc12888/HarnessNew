from src.memory.store import MemoryStore


class SessionMemory(MemoryStore):
    def __init__(self):
        self._data: dict = {}

    def save(self, key: str, value) -> None:
        self._data[key] = value

    def load(self, key: str):
        return self._data.get(key)

    def list_keys(self) -> list[str]:
        return list(self._data.keys())

    def delete(self, key: str) -> None:
        self._data.pop(key, None)