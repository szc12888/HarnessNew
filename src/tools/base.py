from abc import ABC, abstractmethod
from src.core.types import ToolResult


class Tool(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        ...

    @property
    @abstractmethod
    def parameters(self) -> dict:
        ...

    @abstractmethod
    def execute(self, params: dict) -> ToolResult:
        ...