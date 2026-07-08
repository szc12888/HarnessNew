from dataclasses import dataclass


@dataclass
class WebUIRequest:
    user_input: str


@dataclass
class WebUIResponse:
    result: str
    tool_calls: list = None