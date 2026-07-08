from abc import ABC, abstractmethod


class MemoryStore(ABC):
    @abstractmethod
    def save(self, key: str, value) -> None:
        ...

    @abstractmethod
    def load(self, key: str):
        ...

    @abstractmethod
    def list_keys(self) -> list[str]:
        ...

    @abstractmethod
    def delete(self, key: str) -> None:
        ...