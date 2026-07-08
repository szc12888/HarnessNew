# Coding Agent Harness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an interactive CLI coding agent harness with self-implemented agent loop, six mechanisms, and feedback loop as the deep dimension.

**Architecture:** AgentRunner 主循环编排 LLMProvider → ActionParser → Guardrail → ToolDispatcher → FeedbackLoop → MemoryStore 六大模块。DeepSeek 默认供应商，mock LLM 驱动确定性测试，Docker 分发，GitHub Actions CI。

**Tech Stack:** Python 3.11+, openai SDK, rich + prompt_toolkit, keyring, PyYAML + pydantic, pytest, Docker

## Global Constraints

- 自实现 Agent 主循环，禁用 LangChain AgentExecutor / AutoGen / CrewAI
- 机制必须是代码，不能是提示词（反馈信号 = 校验器代码，护栏 = 拦截代码）
- 所有核心机制用 Mock LLM 做确定性单元测试
- TDD 强制：先写失败测试（红 commit）→ 实现（绿 commit）→ 重构
- 凭据绝不硬编码/提交 Git，通过 keyring 存储
- 每个 task 完成后：用户确认 → 两阶段评审（spec 合规 → 代码质量）
- AGENT_LOG 边做边写，commit message 标注 `[subagent: xxx]`
- 对话历史在 AgentRunner.run() 首轮实现即持久化

---

## Task 依赖与可并行性

| Task | 依赖 | 可并行 |
|------|------|--------|
| T1 项目脚手架 | — | — |
| T2 核心数据类型 | T1 | T3 并行 |
| T3 配置系统 | T1 | T2 并行 |
| T4 LLMProvider ABC + MockProvider | T1, T2 | T5, T6, T7, T8 并行 |
| T5 ActionParser | T2 | T4, T6, T7, T8 并行 |
| T6 MemoryStore | T1, T2 | T4, T5, T7, T8 并行 |
| T7 Tool 基类 + ToolDispatcher | T2 | T4, T5, T6, T8 并行 |
| T8 Guardrail 护栏 | T2 | T4, T5, T6, T7 并行 |
| T9 四个具体工具 | T2, T7 | — |
| T10 FeedbackAnalyzer + FailureClassifier | T2 | T11, T12 并行 |
| T11 FeedbackFormatter | T2, T10 | T12 并行 |
| T12 RetryPolicy 决策引擎 | T2, T10 | T11 并行 |
| T13 FeedbackLoop 总成 | T10, T11, T12 | — |
| T14 ContextBuilder | T2, T6 | — |
| T15 AgentRunner 主循环 | T4, T5, T7, T8, T13, T14 | — |
| T16 DeepSeekProvider + OpenAIProvider | T4 | — |
| T17 CLI 入口 | T3, T15, T16 | — |
| T18 机制演示测试 | T15 | T19 并行 |
| T19 CI + Docker + README | T17 | T18 并行 |
| T20 全量测试验证 | T18, T19 | — |

---

### Task 1: 项目脚手架

**Files:**
- Create: `pyproject.toml`
- Create: `config.yaml`
- Create: `src/__init__.py`
- Create: `src/core/__init__.py`
- Create: `src/llm/__init__.py`
- Create: `src/tools/__init__.py`
- Create: `src/guardrail/__init__.py`
- Create: `src/feedback/__init__.py`
- Create: `src/context/__init__.py`
- Create: `src/memory/__init__.py`
- Create: `src/cli/__init__.py`
- Create: `src/webui/__init__.py`
- Create: `tests/__init__.py`
- Create: `.gitignore`

**Interfaces:**
- Produces: 项目目录结构、依赖声明、默认配置

- [x] **Step 1: 创建 pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "coding-agent-harness"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "openai>=1.0.0",
    "rich>=13.0.0",
    "prompt-toolkit>=3.0.0",
    "keyring>=24.0.0",
    "pyyaml>=6.0",
    "pydantic>=2.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-cov>=4.0.0",
]

[tool.setuptools.packages.find]
where = ["."]
include = ["src*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
```

- [x] **Step 2: 创建 config.yaml**

```yaml
llm:
  provider: deepseek
  model: deepseek-reasoner
  base_url: https://api.deepseek.com
  max_tokens: 4096

workspace: "."

guardrail:
  blacklist:
    - "rm -rf"
    - "DROP TABLE"
    - "git push --force"
    - "chmod 777"
    - "> /dev/sda"
  confirm_list:
    - "git push"
    - "npm publish"
    - "docker push"
    - "pip install"

retry:
  max_retries: 3
  max_iterations: 20

shell:
  timeout: 30
```

- [x] **Step 3: 创建目录结构和 __init__.py 文件**

```bash
mkdir -p src/core src/llm src/tools src/guardrail src/feedback src/context src/memory src/cli src/webui tests
```

- [x] **Step 4: 创建 .gitignore**

```
__pycache__/
*.pyc
.env
*.egg-info/
dist/
build/
.pytest_cache/
.mypy_cache/
/keyring/
/memory/
workspace/
```

- [x] **Step 5: 验证**

```bash
python -c "import src; print('OK')"
```

- [x] **Step 6: Commit**

```bash
git add -A
git commit -m "feat: add project scaffolding [subagent: general]"
```

---

### Task 2: 核心数据类型

**Files:**
- Create: `src/core/types.py`
- Test: `tests/test_types.py`

**Interfaces:**
- Produces:
  - `ToolCall(name: str, args: dict)`
  - `ToolStatus(SUCCESS, ERROR)` enum
  - `ToolResult(status: ToolStatus, data: str, error: str)`
  - `FailureCategory` enum (TEST_FAILURE, SHELL_ERROR, LINT_ERROR, GUARDRAIL_BLOCK, PERMISSION_ERROR, SUCCESS)
  - `Feedback(category: FailureCategory, summary: str, details: str)`
  - `RetryAction(RETRY, AUTO_FIX, HITL, STOP, CONTINUE)` enum
  - `RetryDecision(action: RetryAction, reason: str, max_retries: int)`
  - `StructuredFeedback(status: str, type: str, summary: str, details: str, suggestion: str)`
  - `Message(role: str, content: str)`
  - `GuardResult(PASS, BLOCK, NEED_CONFIRM)` enum

- [x] **Step 1: 写失败测试**

```python
# tests/test_types.py
from dataclasses import asdict
from src.core.types import (
    ToolCall, ToolStatus, ToolResult,
    FailureCategory, Feedback,
    RetryAction, RetryDecision,
    StructuredFeedback, Message,
    GuardResult,
)


def test_tool_call_creation():
    tc = ToolCall(name="read_file", args={"path": "test.py"})
    assert tc.name == "read_file"
    assert tc.args == {"path": "test.py"}


def test_tool_result_success():
    tr = ToolResult(status=ToolStatus.SUCCESS, data="content", error="")
    assert tr.status == ToolStatus.SUCCESS
    assert tr.data == "content"


def test_tool_result_error():
    tr = ToolResult(status=ToolStatus.ERROR, data="", error="file not found")
    assert tr.status == ToolStatus.ERROR
    assert tr.error == "file not found"


def test_failure_category_values():
    assert FailureCategory.TEST_FAILURE.value == "test_failure"
    assert FailureCategory.SHELL_ERROR.value == "shell_error"
    assert FailureCategory.LINT_ERROR.value == "lint_error"
    assert FailureCategory.GUARDRAIL_BLOCK.value == "guardrail_block"
    assert FailureCategory.PERMISSION_ERROR.value == "permission_error"
    assert FailureCategory.SUCCESS.value == "success"


def test_feedback_creation():
    fb = Feedback(category=FailureCategory.SUCCESS, summary="ok", details="all passed")
    assert fb.category == FailureCategory.SUCCESS


def test_retry_action_values():
    assert RetryAction.RETRY.value == "retry"
    assert RetryAction.AUTO_FIX.value == "auto_fix"
    assert RetryAction.HITL.value == "hitl"
    assert RetryAction.STOP.value == "stop"
    assert RetryAction.CONTINUE.value == "continue"


def test_retry_decision_creation():
    rd = RetryDecision(action=RetryAction.RETRY, reason="test failed", max_retries=3)
    assert rd.action == RetryAction.RETRY


def test_structured_feedback_creation():
    sf = StructuredFeedback(status="error", type="test_failure", summary="failed", details="3 tests failed", suggestion="check logic")
    assert sf.status == "error"


def test_message_creation():
    msg = Message(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"


def test_guard_result_values():
    assert GuardResult.PASS.value == "pass"
    assert GuardResult.BLOCK.value == "block"
    assert GuardResult.NEED_CONFIRM.value == "need_confirm"
```

- [x] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_types.py -v
```

- [x] **Step 3: 实现核心数据类型**

```python
# src/core/types.py
from dataclasses import dataclass, field
from enum import Enum


class ToolStatus(Enum):
    SUCCESS = "success"
    ERROR = "error"


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class ToolResult:
    status: ToolStatus
    data: str = ""
    error: str = ""


class FailureCategory(Enum):
    TEST_FAILURE = "test_failure"
    SHELL_ERROR = "shell_error"
    LINT_ERROR = "lint_error"
    GUARDRAIL_BLOCK = "guardrail_block"
    PERMISSION_ERROR = "permission_error"
    SUCCESS = "success"


@dataclass
class Feedback:
    category: FailureCategory
    summary: str = ""
    details: str = ""


class RetryAction(Enum):
    RETRY = "retry"
    AUTO_FIX = "auto_fix"
    HITL = "hitl"
    STOP = "stop"
    CONTINUE = "continue"


@dataclass
class RetryDecision:
    action: RetryAction
    reason: str = ""
    max_retries: int = 3


@dataclass
class StructuredFeedback:
    status: str = ""
    type: str = ""
    summary: str = ""
    details: str = ""
    suggestion: str = ""


@dataclass
class Message:
    role: str
    content: str


class GuardResult(Enum):
    PASS = "pass"
    BLOCK = "block"
    NEED_CONFIRM = "need_confirm"
```

- [x] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_types.py -v
```

- [x] **Step 5: Commit（绿）**

```bash
git add src/core/types.py tests/test_types.py
git commit -m "feat: add core data types [subagent: general]"
```

---

### Task 3: 配置系统

**Files:**
- Create: `src/core/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: T1 (config.yaml)
- Produces:
  - `LLMConfig(provider: str, model: str, base_url: str, max_tokens: int)`
  - `GuardrailConfig(blacklist: list[str], confirm_list: list[str])`
  - `RetryConfig(max_retries: int, max_iterations: int)`
  - `ShellConfig(timeout: int)`
  - `AppConfig(llm: LLMConfig, workspace: str, guardrail: GuardrailConfig, retry: RetryConfig, shell: ShellConfig)`
  - `load_config(path: str = "config.yaml") -> AppConfig`

- [x] **Step 1: 写失败测试**

```python
# tests/test_config.py
import tempfile
import os
import yaml
from src.core.config import load_config, AppConfig


def test_load_config_defaults():
    config = load_config("config.yaml")
    assert config.llm.provider == "deepseek"
    assert config.llm.model == "deepseek-reasoner"
    assert config.llm.base_url == "https://api.deepseek.com"
    assert config.workspace == "."
    assert "rm -rf" in config.guardrail.blacklist
    assert config.retry.max_retries == 3
    assert config.retry.max_iterations == 20
    assert config.shell.timeout == 30


def test_load_config_custom():
    custom = {
        "llm": {"provider": "openai", "model": "gpt-4o", "base_url": "https://api.openai.com/v1", "max_tokens": 2048},
        "workspace": "/tmp",
        "guardrail": {"blacklist": ["rm"], "confirm_list": ["git push"]},
        "retry": {"max_retries": 5, "max_iterations": 10},
        "shell": {"timeout": 60},
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump(custom, f)
        path = f.name
    try:
        config = load_config(path)
        assert config.llm.provider == "openai"
        assert config.workspace == "/tmp"
        assert config.retry.max_retries == 5
    finally:
        os.unlink(path)
```

- [x] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_config.py -v
```

- [x] **Step 3: 实现配置系统**

```python
# src/core/config.py
from pydantic import BaseModel
import yaml


class LLMConfig(BaseModel):
    provider: str = "deepseek"
    model: str = "deepseek-reasoner"
    base_url: str = "https://api.deepseek.com"
    max_tokens: int = 4096


class GuardrailConfig(BaseModel):
    blacklist: list[str] = []
    confirm_list: list[str] = []


class RetryConfig(BaseModel):
    max_retries: int = 3
    max_iterations: int = 20


class ShellConfig(BaseModel):
    timeout: int = 30


class AppConfig(BaseModel):
    llm: LLMConfig = LLMConfig()
    workspace: str = "."
    guardrail: GuardrailConfig = GuardrailConfig()
    retry: RetryConfig = RetryConfig()
    shell: ShellConfig = ShellConfig()


def load_config(path: str = "config.yaml") -> AppConfig:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return AppConfig(**data)
```

- [x] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_config.py -v
```

- [x] **Step 5: Commit（绿）**

```bash
git add src/core/config.py tests/test_config.py
git commit -m "feat: add config system with pydantic [subagent: general]"
```

---

### Task 4: LLMProvider ABC + MockProvider

**Files:**
- Create: `src/llm/provider.py`
- Create: `src/llm/mock_provider.py`
- Test: `tests/test_llm_provider.py`

**Interfaces:**
- Consumes: T2 (ToolCall, Message)
- Produces:
  - `ChatResponse(content: str, tool_calls: list[ToolCall] | None)`
  - `ToolSchema(function_name: str, description: str, parameters: dict)`
  - `LLMProvider(ABC)` with `chat(messages: list[Message], tools: list[ToolSchema]) -> ChatResponse`
  - `MockProvider(mock_responses: list[ChatResponse])` - 按顺序返回预设响应

- [ ] **Step 1: 写失败测试**

```python
# tests/test_llm_provider.py
import pytest
from src.core.types import ToolCall, Message
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.llm.mock_provider import MockProvider


class TestLLMProviderAbstract:
    def test_cannot_instantiate_abc(self):
        with pytest.raises(TypeError):
            LLMProvider()


def test_chat_response_text():
    cr = ChatResponse(content="hello")
    assert cr.content == "hello"
    assert cr.tool_calls is None


def test_chat_response_tool_call():
    tc = ToolCall(name="read_file", args={"path": "test.py"})
    cr = ChatResponse(content="", tool_calls=[tc])
    assert cr.content == ""
    assert len(cr.tool_calls) == 1
    assert cr.tool_calls[0].name == "read_file"


def test_tool_schema():
    schema = ToolSchema(
        function_name="read_file",
        description="Read a file",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}},
    )
    assert schema.function_name == "read_file"


def test_mock_provider_returns_preset_responses():
    responses = [
        ChatResponse(content="", tool_calls=[ToolCall(name="read_file", args={"path": "a.py"})]),
        ChatResponse(content="done"),
    ]
    provider = MockProvider(responses)
    result1 = provider.chat([], [])
    assert result1.tool_calls[0].name == "read_file"
    result2 = provider.chat([], [])
    assert result2.content == "done"


def test_mock_provider_raises_when_exhausted():
    provider = MockProvider([ChatResponse(content="only")])
    provider.chat([], [])
    with pytest.raises(IndexError):
        provider.chat([], [])


def test_mock_provider_returns_empty_for_no_responses():
    provider = MockProvider([])
    result = provider.chat([], [])
    assert result.content == ""
    assert result.tool_calls is None


def test_mock_provider_tool_schema():
    provider = MockProvider([])
    assert provider.tool_schema() == []
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_llm_provider.py -v
```

- [ ] **Step 3: 实现 LLMProvider ABC + MockProvider**

```python
# src/llm/provider.py
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from src.core.types import ToolCall, Message


@dataclass
class ToolSchema:
    function_name: str
    description: str
    parameters: dict = field(default_factory=dict)


@dataclass
class ChatResponse:
    content: str = ""
    tool_calls: list[ToolCall] | None = None


class LLMProvider(ABC):
    @abstractmethod
    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        ...

    @abstractmethod
    def tool_schema(self) -> list[ToolSchema]:
        ...
```

```python
# src/llm/mock_provider.py
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.core.types import Message


class MockProvider(LLMProvider):
    def __init__(self, responses: list[ChatResponse] | None = None):
        self._responses = responses or []
        self._index = 0

    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        if self._index >= len(self._responses):
            return ChatResponse(content="")
        response = self._responses[self._index]
        self._index += 1
        return response

    def tool_schema(self) -> list[ToolSchema]:
        return []
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_llm_provider.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/llm/provider.py src/llm/mock_provider.py tests/test_llm_provider.py
git commit -m "feat: add LLMProvider ABC and MockProvider [subagent: general]"
```

---

### Task 5: ActionParser

**Files:**
- Create: `src/llm/parser.py`
- Test: `tests/test_action_parser.py`

**Interfaces:**
- Consumes: T2 (ToolCall, Message), T4 (ChatResponse)
- Produces:
  - `ActionParser` with `parse(response: ChatResponse) -> ToolCall | Message`
  - 文本响应返回 `Message(role="assistant", content=response.content)`
  - 工具调用返回第一个 ToolCall

- [ ] **Step 1: 写失败测试**

```python
# tests/test_action_parser.py
from src.core.types import ToolCall, Message
from src.llm.provider import ChatResponse
from src.llm.parser import ActionParser


def test_parse_text_response():
    parser = ActionParser()
    response = ChatResponse(content="hello world")
    result = parser.parse(response)
    assert isinstance(result, Message)
    assert result.role == "assistant"
    assert result.content == "hello world"


def test_parse_tool_call():
    parser = ActionParser()
    tc = ToolCall(name="read_file", args={"path": "test.py"})
    response = ChatResponse(content="", tool_calls=[tc])
    result = parser.parse(response)
    assert isinstance(result, ToolCall)
    assert result.name == "read_file"
    assert result.args == {"path": "test.py"}


def test_parse_empty_response():
    parser = ActionParser()
    response = ChatResponse(content="", tool_calls=[])
    result = parser.parse(response)
    assert isinstance(result, Message)
    assert result.role == "assistant"
    assert result.content == ""


def test_parse_multiple_tool_calls_returns_first():
    parser = ActionParser()
    tc1 = ToolCall(name="read_file", args={"path": "a.py"})
    tc2 = ToolCall(name="write_file", args={"path": "b.py", "content": "x"})
    response = ChatResponse(content="", tool_calls=[tc1, tc2])
    result = parser.parse(response)
    assert isinstance(result, ToolCall)
    assert result.name == "read_file"
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_action_parser.py -v
```

- [ ] **Step 3: 实现 ActionParser**

```python
# src/llm/parser.py
from src.core.types import ToolCall, Message
from src.llm.provider import ChatResponse


class ActionParser:
    def parse(self, response: ChatResponse) -> ToolCall | Message:
        if response.tool_calls and len(response.tool_calls) > 0:
            return response.tool_calls[0]
        return Message(role="assistant", content=response.content)
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_action_parser.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/llm/parser.py tests/test_action_parser.py
git commit -m "feat: add ActionParser [subagent: general]"
```

---

### Task 6: MemoryStore

**Files:**
- Create: `src/memory/store.py`
- Create: `src/memory/session_memory.py`
- Create: `src/memory/project_memory.py`
- Test: `tests/test_memory.py`

**Interfaces:**
- Consumes: T2 (Message)
- Produces:
  - `MemoryStore(ABC)` with `save(key, value)`, `load(key)`, `list_keys()`, `delete(key)`
  - `SessionMemory` - 内存 dict，存储会话对话历史
  - `ProjectMemory` - JSON 文件持久化，存储项目约定/决策

- [ ] **Step 1: 写失败测试**

```python
# tests/test_memory.py
import tempfile
import os
import json
from src.memory.store import MemoryStore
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


def test_project_memory_list_keys():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "memory.json")
        mem = ProjectMemory(path)
        mem.save("a", 1)
        mem.save("b", 2)
        assert set(mem.list_keys()) == {"a", "b"}
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_memory.py -v
```

- [ ] **Step 3: 实现 MemoryStore**

```python
# src/memory/store.py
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
```

```python
# src/memory/session_memory.py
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
```

```python
# src/memory/project_memory.py
import json
import os
from src.memory.store import MemoryStore


class ProjectMemory(MemoryStore):
    def __init__(self, filepath: str = "memory/project.json"):
        self._filepath = filepath
        self._data: dict = {}
        self._ensure_file()

    def _ensure_file(self):
        if os.path.exists(self._filepath):
            with open(self._filepath, "r", encoding="utf-8") as f:
                self._data = json.load(f)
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
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_memory.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/memory/ tests/test_memory.py
git commit -m "feat: add MemoryStore with SessionMemory and ProjectMemory [subagent: general]"
```

---

### Task 7: Tool 基类 + ToolDispatcher

**Files:**
- Create: `src/tools/base.py`
- Create: `src/tools/dispatcher.py`
- Test: `tests/test_tool_dispatcher.py`

**Interfaces:**
- Consumes: T2 (ToolCall, ToolResult, ToolStatus)
- Produces:
  - `Tool(ABC)` with `name: str`, `description: str`, `parameters: dict`, `execute(params: dict) -> ToolResult`
  - `ToolDispatcher` with `register(tool: Tool)`, `dispatch(call: ToolCall) -> ToolResult`
  - dispatcher 纯执行，不含护栏

- [ ] **Step 1: 写失败测试**

```python
# tests/test_tool_dispatcher.py
import pytest
from src.core.types import ToolCall, ToolResult, ToolStatus
from src.tools.base import Tool
from src.tools.dispatcher import ToolDispatcher


class MockTool(Tool):
    @property
    def name(self) -> str:
        return "mock_tool"

    @property
    def description(self) -> str:
        return "A mock tool for testing"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {"arg1": {"type": "string"}}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.SUCCESS, data=f"executed with {params}")


class FailingTool(Tool):
    @property
    def name(self) -> str:
        return "failing"

    @property
    def description(self) -> str:
        return "Always fails"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.ERROR, error="intentional failure")


def test_register_and_dispatch():
    dispatcher = ToolDispatcher()
    dispatcher.register(MockTool())
    result = dispatcher.dispatch(ToolCall(name="mock_tool", args={"arg1": "hello"}))
    assert result.status == ToolStatus.SUCCESS
    assert "hello" in result.data


def test_dispatch_unknown_tool():
    dispatcher = ToolDispatcher()
    result = dispatcher.dispatch(ToolCall(name="nonexistent", args={}))
    assert result.status == ToolStatus.ERROR
    assert "unknown" in result.error.lower()


def test_dispatch_execution_error():
    dispatcher = ToolDispatcher()
    dispatcher.register(FailingTool())
    result = dispatcher.dispatch(ToolCall(name="failing", args={}))
    assert result.status == ToolStatus.ERROR
    assert result.error == "intentional failure"


def test_list_tools():
    dispatcher = ToolDispatcher()
    dispatcher.register(MockTool())
    dispatcher.register(FailingTool())
    tools = dispatcher.list_tools()
    assert len(tools) == 2


def test_register_duplicate_tool_overwrites():
    dispatcher = ToolDispatcher()
    dispatcher.register(MockTool())
    dispatcher.register(MockTool())
    assert len(dispatcher.list_tools()) == 1
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_tool_dispatcher.py -v
```

- [ ] **Step 3: 实现 Tool 基类 + ToolDispatcher**

```python
# src/tools/base.py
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
```

```python
# src/tools/dispatcher.py
from src.core.types import ToolCall, ToolResult, ToolStatus
from src.tools.base import Tool


class ToolDispatcher:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def dispatch(self, call: ToolCall) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"Unknown tool: {call.name}",
            )
        try:
            return tool.execute(call.args)
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=str(e),
            )

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_tool_dispatcher.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/tools/base.py src/tools/dispatcher.py tests/test_tool_dispatcher.py
git commit -m "feat: add Tool ABC and ToolDispatcher [subagent: general]"
```

---

### Task 8: Guardrail 护栏

**Files:**
- Create: `src/guardrail/guardrail.py`
- Test: `tests/test_guardrail.py`

**Interfaces:**
- Consumes: T2 (ToolCall, GuardResult)
- Produces:
  - `Guardrail(workspace: str, blacklist: list[str], confirm_list: list[str])`
  - `check(call: ToolCall) -> GuardResult`
  - 黑名单命令 → BLOCK；确认列表命令 → NEED_CONFIRM；路径越界 → BLOCK；通过 → PASS

- [ ] **Step 1: 写失败测试**

```python
# tests/test_guardrail.py
import os
from src.core.types import ToolCall, GuardResult
from src.guardrail.guardrail import Guardrail


def test_shell_blacklist_blocks():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="shell", args={"command": "rm -rf /"}))
    assert result == GuardResult.BLOCK


def test_shell_confirm_list_needs_confirm():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=["git push"])
    result = guard.check(ToolCall(name="shell", args={"command": "git push origin main"}))
    assert result == GuardResult.NEED_CONFIRM


def test_safe_shell_passes():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="shell", args={"command": "ls -la"}))
    assert result == GuardResult.PASS


def test_blacklist_takes_priority_over_confirm():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=["rm -rf"])
    result = guard.check(ToolCall(name="shell", args={"command": "rm -rf /"}))
    assert result == GuardResult.BLOCK


def test_write_file_inside_workspace_passes():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "/tmp/ws/file.py"}))
    assert result == GuardResult.PASS


def test_write_file_outside_workspace_blocks():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "/etc/passwd"}))
    assert result == GuardResult.BLOCK


def test_relative_path_resolves_to_workspace():
    guard = Guardrail(workspace="/tmp/ws", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="write_file", args={"path": "subdir/file.py"}))
    assert result == GuardResult.PASS


def test_read_file_passes_for_any_type():
    guard = Guardrail(workspace="/tmp", blacklist=[], confirm_list=[])
    result = guard.check(ToolCall(name="read_file", args={"path": "file.py"}))
    assert result == GuardResult.PASS


def test_non_file_tools_pass():
    guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
    result = guard.check(ToolCall(name="run_test", args={"command": "pytest"}))
    assert result == GuardResult.PASS
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_guardrail.py -v
```

- [ ] **Step 3: 实现 Guardrail**

```python
# src/guardrail/guardrail.py
import os
from src.core.types import ToolCall, GuardResult


class Guardrail:
    def __init__(self, workspace: str, blacklist: list[str], confirm_list: list[str]):
        self._workspace = os.path.abspath(workspace)
        self._blacklist = blacklist
        self._confirm_list = confirm_list

    def check(self, call: ToolCall) -> GuardResult:
        if call.name == "shell":
            return self._check_shell(call)
        if call.name in ("write_file", "read_file"):
            return self._check_file_path(call)
        return GuardResult.PASS

    def _check_shell(self, call: ToolCall) -> GuardResult:
        command = call.args.get("command", "")
        for pattern in self._blacklist:
            if pattern in command:
                return GuardResult.BLOCK
        for pattern in self._confirm_list:
            if pattern in command:
                return GuardResult.NEED_CONFIRM
        return GuardResult.PASS

    def _check_file_path(self, call: ToolCall) -> GuardResult:
        path = call.args.get("path", "")
        if not path:
            return GuardResult.PASS
        abs_path = os.path.abspath(os.path.join(self._workspace, path))
        if not abs_path.startswith(self._workspace):
            return GuardResult.BLOCK
        return GuardResult.PASS
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_guardrail.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/guardrail/guardrail.py tests/test_guardrail.py
git commit -m "feat: add Guardrail with blacklist, confirm list, and path sandbox [subagent: general]"
```

---

### Task 9: 四个具体工具

**Files:**
- Create: `src/tools/read_file.py`
- Create: `src/tools/write_file.py`
- Create: `src/tools/shell.py`
- Create: `src/tools/run_test.py`
- Test: `tests/test_tools.py`

**Interfaces:**
- Consumes: T2 (ToolResult, ToolStatus), T7 (Tool ABC)
- Produces:
  - `ReadFileTool` - 读取完整文件或指定行范围（start_line, end_line）
  - `WriteFileTool` - 创建/覆盖文件，或按行区间替换
  - `ShellTool` - 执行 shell 命令，超时 + cwd
  - `RunTestTool` - 运行测试命令，捕获 stdout/stderr

- [ ] **Step 1: 写失败测试**

```python
# tests/test_tools.py
import os
import tempfile
import subprocess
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
        result = tool.execute({"command": "pwd", "cwd": "/tmp"})
        assert result.status == ToolStatus.SUCCESS
        assert "/tmp" in result.data


class TestRunTestTool:
    def test_run_pytest_pass(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = os.path.join(tmpdir, "test_sample.py")
            with open(test_file, "w") as f:
                f.write("def test_pass(): assert 1 == 1\n")
            tool = RunTestTool()
            result = tool.execute({"command": f"pytest {test_file} -v"})
            assert result.status == ToolStatus.SUCCESS

    def test_run_pytest_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = os.path.join(tmpdir, "test_sample.py")
            with open(test_file, "w") as f:
                f.write("def test_fail(): assert 1 == 2\n")
            tool = RunTestTool()
            result = tool.execute({"command": f"pytest {test_file} -v"})
            assert result.status == ToolStatus.ERROR
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_tools.py -v
```

- [ ] **Step 3: 实现四个具体工具**

```python
# src/tools/read_file.py
import os
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class ReadFileTool(Tool):
    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return "Read a file. Supports optional start_line and end_line for partial reads."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to read"},
                "start_line": {"type": "integer", "description": "Start line (1-indexed, optional)"},
                "end_line": {"type": "integer", "description": "End line (1-indexed, inclusive, optional)"},
            },
            "required": ["path"],
        }

    def execute(self, params: dict) -> ToolResult:
        path = params["path"]
        start = params.get("start_line")
        end = params.get("end_line")
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if start is not None:
                start_idx = max(0, start - 1)
                end_idx = end if end is not None else len(lines)
                lines = lines[start_idx:end_idx]
            content = "".join(lines)
            return ToolResult(status=ToolStatus.SUCCESS, data=content)
        except FileNotFoundError:
            return ToolResult(status=ToolStatus.ERROR, error=f"File not found: {path}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))
```

```python
# src/tools/write_file.py
import os
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class WriteFileTool(Tool):
    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return "Create or overwrite a file, or replace lines in an existing file by start_line/end_line."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to write"},
                "content": {"type": "string", "description": "Content to write"},
                "start_line": {"type": "integer", "description": "Start line to replace (1-indexed, optional)"},
                "end_line": {"type": "integer", "description": "End line to replace (1-indexed, inclusive, optional)"},
            },
            "required": ["path", "content"],
        }

    def execute(self, params: dict) -> ToolResult:
        path = params["path"]
        content = params["content"]
        start = params.get("start_line")
        end = params.get("end_line")
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            if start is not None and os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                start_idx = max(0, start - 1)
                end_idx = end if end is not None else start
                before = lines[:start_idx]
                after = lines[end_idx:]
                new_lines = before + [content + "\n"] + after
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(new_lines)
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
            return ToolResult(status=ToolStatus.SUCCESS, data=f"Written to {path}")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))
```

```python
# src/tools/shell.py
import subprocess
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class ShellTool(Tool):
    def __init__(self, timeout: int = 30):
        self._timeout = timeout

    @property
    def name(self) -> str:
        return "shell"

    @property
    def description(self) -> str:
        return "Execute a shell command with optional timeout and working directory."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "cwd": {"type": "string", "description": "Working directory (optional)"},
                "timeout": {"type": "integer", "description": "Timeout in seconds (optional)"},
            },
            "required": ["command"],
        }

    def execute(self, params: dict) -> ToolResult:
        command = params["command"]
        cwd = params.get("cwd", ".")
        timeout = params.get("timeout", self._timeout)
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = result.stdout + result.stderr
            if result.returncode == 0:
                return ToolResult(status=ToolStatus.SUCCESS, data=output)
            return ToolResult(status=ToolStatus.ERROR, error=output)
        except subprocess.TimeoutExpired:
            return ToolResult(status=ToolStatus.ERROR, error=f"Command timed out after {timeout}s")
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))
```

```python
# src/tools/run_test.py
import subprocess
from src.core.types import ToolResult, ToolStatus
from src.tools.base import Tool


class RunTestTool(Tool):
    @property
    def name(self) -> str:
        return "run_test"

    @property
    def description(self) -> str:
        return "Run a test command (e.g., pytest) and capture output."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Test command to run"},
                "cwd": {"type": "string", "description": "Working directory (optional)"},
            },
            "required": ["command"],
        }

    def execute(self, params: dict) -> ToolResult:
        command = params["command"]
        cwd = params.get("cwd", ".")
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=120,
            )
            output = result.stdout + result.stderr
            if result.returncode == 0:
                return ToolResult(status=ToolStatus.SUCCESS, data=output)
            return ToolResult(status=ToolStatus.ERROR, error=output)
        except Exception as e:
            return ToolResult(status=ToolStatus.ERROR, error=str(e))
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_tools.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/tools/read_file.py src/tools/write_file.py src/tools/shell.py src/tools/run_test.py tests/test_tools.py
git commit -m "feat: add ReadFile, WriteFile, Shell, RunTest tools [subagent: general]"
```

---

### Task 10: FeedbackAnalyzer + FailureClassifier

**Files:**
- Create: `src/feedback/analyzer.py`
- Create: `src/feedback/classifier.py`
- Test: `tests/test_analyzer.py`

**Interfaces:**
- Consumes: T2 (ToolResult, Feedback, FailureCategory, ToolStatus)
- Produces:
  - `FeedbackAnalyzer` with `analyze(result: ToolResult, tool_name: str) -> Feedback`
  - `FailureClassifier` with `classify(feedback: Feedback) -> FailureCategory`
  - 测试失败（run_test + ERROR）→ TEST_FAILURE
  - shell 失败（shell + ERROR）→ SHELL_ERROR
  - 成功 → SUCCESS
  - 其他错误 → PERMISSION_ERROR

- [ ] **Step 1: 写失败测试**

```python
# tests/test_analyzer.py
from src.core.types import ToolResult, ToolStatus, FailureCategory
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier


class TestFeedbackAnalyzer:
    def test_success_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.SUCCESS, data="3 passed")
        feedback = analyzer.analyze(result, "run_test")
        assert feedback.category == FailureCategory.SUCCESS

    def test_test_failure_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed, 2 passed")
        feedback = analyzer.analyze(result, "run_test")
        assert feedback.category == FailureCategory.TEST_FAILURE

    def test_shell_error_result(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.ERROR, error="command not found")
        feedback = analyzer.analyze(result, "shell")
        assert feedback.category == FailureCategory.SHELL_ERROR

    def test_success_with_other_tool(self):
        analyzer = FeedbackAnalyzer()
        result = ToolResult(status=ToolStatus.SUCCESS, data="file written")
        feedback = analyzer.analyze(result, "write_file")
        assert feedback.category == FailureCategory.SUCCESS


class TestFailureClassifier:
    def test_classify_test_failure(self):
        from src.core.types import Feedback
        fb = Feedback(category=FailureCategory.TEST_FAILURE, summary="test failed")
        result = FailureClassifier.classify(fb)
        assert result == FailureCategory.TEST_FAILURE

    def test_classify_shell_error(self):
        from src.core.types import Feedback
        fb = Feedback(category=FailureCategory.SHELL_ERROR, summary="cmd failed")
        result = FailureClassifier.classify(fb)
        assert result == FailureCategory.SHELL_ERROR

    def test_classify_success(self):
        from src.core.types import Feedback
        fb = Feedback(category=FailureCategory.SUCCESS, summary="ok")
        result = FailureClassifier.classify(fb)
        assert result == FailureCategory.SUCCESS
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_analyzer.py -v
```

- [ ] **Step 3: 实现 FeedbackAnalyzer + FailureClassifier**

```python
# src/feedback/analyzer.py
from src.core.types import ToolResult, ToolStatus, Feedback, FailureCategory


class FeedbackAnalyzer:
    def analyze(self, result: ToolResult, tool_name: str) -> Feedback:
        if result.status == ToolStatus.SUCCESS:
            return Feedback(
                category=FailureCategory.SUCCESS,
                summary="Success",
                details=result.data,
            )
        if tool_name == "run_test":
            return Feedback(
                category=FailureCategory.TEST_FAILURE,
                summary="Test failure",
                details=result.error,
            )
        if tool_name == "shell":
            return Feedback(
                category=FailureCategory.SHELL_ERROR,
                summary="Shell error",
                details=result.error,
            )
        return Feedback(
            category=FailureCategory.SHELL_ERROR,
            summary="Error",
            details=result.error,
        )
```

```python
# src/feedback/classifier.py
from src.core.types import Feedback, FailureCategory


class FailureClassifier:
    @staticmethod
    def classify(feedback: Feedback) -> FailureCategory:
        return feedback.category
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_analyzer.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/feedback/analyzer.py src/feedback/classifier.py tests/test_analyzer.py
git commit -m "feat: add FeedbackAnalyzer and FailureClassifier [subagent: general]"
```

---

### Task 11: FeedbackFormatter

**Files:**
- Create: `src/feedback/formatter.py`
- Test: `tests/test_formatter.py`

**Interfaces:**
- Consumes: T2 (Feedback, StructuredFeedback, FailureCategory)
- Produces:
  - `FeedbackFormatter` with `format(feedback: Feedback) -> StructuredFeedback`
  - 每种 FailureCategory 生成对应的结构化反馈消息

- [ ] **Step 1: 写失败测试**

```python
# tests/test_formatter.py
from src.core.types import Feedback, FailureCategory, StructuredFeedback
from src.feedback.formatter import FeedbackFormatter


class TestFeedbackFormatter:
    def test_format_test_failure(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.TEST_FAILURE, summary="test failed", details="AssertionError: 1 != 2")
        result = fmt.format(fb)
        assert result.status == "error"
        assert result.type == "test_failure"
        assert "test failure" in result.summary.lower()
        assert "AssertionError" in result.details

    def test_format_shell_error(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.SHELL_ERROR, summary="cmd failed", details="command not found")
        result = fmt.format(fb)
        assert result.status == "error"
        assert result.type == "shell_error"

    def test_format_success(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.SUCCESS, summary="ok", details="3 passed")
        result = fmt.format(fb)
        assert result.status == "success"
        assert result.type == "success"

    def test_format_guardrail_block(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.GUARDRAIL_BLOCK, summary="blocked", details="rm -rf is blocked")
        result = fmt.format(fb)
        assert result.status == "blocked"
        assert result.type == "guardrail_block"

    def test_format_permission_error(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.PERMISSION_ERROR, summary="denied", details="permission denied")
        result = fmt.format(fb)
        assert result.status == "error"
        assert result.type == "permission_error"

    def test_format_lint_error(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.LINT_ERROR, summary="lint failed", details="E501 line too long")
        result = fmt.format(fb)
        assert result.status == "error"
        assert result.type == "lint_error"

    def test_format_includes_suggestion(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.TEST_FAILURE, summary="failed", details="1 != 2")
        result = fmt.format(fb)
        assert len(result.suggestion) > 0

    def test_format_success_has_empty_suggestion(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.SUCCESS, summary="ok", details="")
        result = fmt.format(fb)
        assert result.suggestion == ""

    def test_format_shell_error_suggestion(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.SHELL_ERROR, summary="failed", details="cmd not found")
        result = fmt.format(fb)
        assert "command" in result.suggestion.lower()

    def test_format_guardrail_block_suggestion(self):
        fmt = FeedbackFormatter()
        fb = Feedback(category=FailureCategory.GUARDRAIL_BLOCK, summary="blocked", details="dangerous")
        result = fmt.format(fb)
        assert "alternative" in result.suggestion.lower() or "confirm" in result.suggestion.lower()
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_formatter.py -v
```

- [ ] **Step 3: 实现 FeedbackFormatter**

```python
# src/feedback/formatter.py
from src.core.types import Feedback, FailureCategory, StructuredFeedback


class FeedbackFormatter:
    _SUGGESTIONS = {
        FailureCategory.TEST_FAILURE: "Review the test failure details and fix the code. Consider edge cases and expected behavior.",
        FailureCategory.SHELL_ERROR: "Check the command syntax and ensure the required tools are installed.",
        FailureCategory.LINT_ERROR: "The code has linting issues. Please fix the style violations.",
        FailureCategory.GUARDRAIL_BLOCK: "This action was blocked by the safety guardrail. Use an alternative approach or confirm with the user.",
        FailureCategory.PERMISSION_ERROR: "Permission denied. Check file permissions or run with appropriate privileges.",
        FailureCategory.SUCCESS: "",
    }

    _TYPE_MAP = {
        FailureCategory.TEST_FAILURE: "test_failure",
        FailureCategory.SHELL_ERROR: "shell_error",
        FailureCategory.LINT_ERROR: "lint_error",
        FailureCategory.GUARDRAIL_BLOCK: "guardrail_block",
        FailureCategory.PERMISSION_ERROR: "permission_error",
        FailureCategory.SUCCESS: "success",
    }

    def format(self, feedback: Feedback) -> StructuredFeedback:
        is_success = feedback.category == FailureCategory.SUCCESS
        return StructuredFeedback(
            status="success" if is_success else ("blocked" if feedback.category == FailureCategory.GUARDRAIL_BLOCK else "error"),
            type=self._TYPE_MAP.get(feedback.category, "unknown"),
            summary=feedback.summary,
            details=feedback.details,
            suggestion=self._SUGGESTIONS.get(feedback.category, ""),
        )
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_formatter.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/feedback/formatter.py tests/test_formatter.py
git commit -m "feat: add FeedbackFormatter with per-category suggestions [subagent: general]"
```

---

### Task 12: RetryPolicy 决策引擎

**Files:**
- Create: `src/feedback/retry_policy.py`
- Test: `tests/test_retry_policy.py`

**Interfaces:**
- Consumes: T2 (FailureCategory, RetryAction, RetryDecision)
- Produces:
  - `RetryPolicy(max_retries: int)` with `decide(category: FailureCategory, retry_count: int) -> RetryDecision`
  - 5 种决策路径全覆盖

- [ ] **Step 1: 写失败测试**

```python
# tests/test_retry_policy.py
from src.core.types import FailureCategory, RetryAction, RetryDecision
from src.feedback.retry_policy import RetryPolicy


class TestRetryPolicy:
    def setup_method(self):
        self.policy = RetryPolicy(max_retries=3)

    def test_test_failure_within_limit_retries(self):
        decision = self.policy.decide(FailureCategory.TEST_FAILURE, 1)
        assert decision.action == RetryAction.RETRY

    def test_test_failure_exceeds_limit_hitl(self):
        decision = self.policy.decide(FailureCategory.TEST_FAILURE, 3)
        assert decision.action == RetryAction.HITL

    def test_shell_error_retries(self):
        decision = self.policy.decide(FailureCategory.SHELL_ERROR, 0)
        assert decision.action == RetryAction.RETRY

    def test_shell_error_exceeds_limit_hitl(self):
        decision = self.policy.decide(FailureCategory.SHELL_ERROR, 3)
        assert decision.action == RetryAction.HITL

    def test_lint_error_auto_fix(self):
        decision = self.policy.decide(FailureCategory.LINT_ERROR, 0)
        assert decision.action == RetryAction.AUTO_FIX

    def test_lint_error_exceeds_limit_hitl(self):
        decision = self.policy.decide(FailureCategory.LINT_ERROR, 3)
        assert decision.action == RetryAction.HITL

    def test_guardrail_block_hitl(self):
        decision = self.policy.decide(FailureCategory.GUARDRAIL_BLOCK, 0)
        assert decision.action == RetryAction.HITL

    def test_permission_error_stop(self):
        decision = self.policy.decide(FailureCategory.PERMISSION_ERROR, 0)
        assert decision.action == RetryAction.STOP

    def test_success_continue(self):
        decision = self.policy.decide(FailureCategory.SUCCESS, 0)
        assert decision.action == RetryAction.CONTINUE

    def test_retry_count_does_not_affect_guardrail_block(self):
        decision = self.policy.decide(FailureCategory.GUARDRAIL_BLOCK, 10)
        assert decision.action == RetryAction.HITL

    def test_retry_count_does_not_affect_permission_error(self):
        decision = self.policy.decide(FailureCategory.PERMISSION_ERROR, 0)
        assert decision.action == RetryAction.STOP

    def test_retry_decision_includes_reason(self):
        decision = self.policy.decide(FailureCategory.TEST_FAILURE, 1)
        assert len(decision.reason) > 0

    def test_retry_decision_includes_max_retries(self):
        decision = self.policy.decide(FailureCategory.TEST_FAILURE, 0)
        assert decision.max_retries == 3

    def test_second_test_failure_still_retries(self):
        decision = self.policy.decide(FailureCategory.TEST_FAILURE, 2)
        assert decision.action == RetryAction.RETRY
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_retry_policy.py -v
```

- [ ] **Step 3: 实现 RetryPolicy**

```python
# src/feedback/retry_policy.py
from src.core.types import FailureCategory, RetryAction, RetryDecision


class RetryPolicy:
    def __init__(self, max_retries: int = 3):
        self._max_retries = max_retries

    def decide(self, category: FailureCategory, retry_count: int) -> RetryDecision:
        if category == FailureCategory.SUCCESS:
            return RetryDecision(action=RetryAction.CONTINUE, reason="Operation succeeded", max_retries=self._max_retries)

        if category == FailureCategory.GUARDRAIL_BLOCK:
            return RetryDecision(action=RetryAction.HITL, reason="Guardrail blocked the action", max_retries=self._max_retries)

        if category == FailureCategory.PERMISSION_ERROR:
            return RetryDecision(action=RetryAction.STOP, reason="Permission denied", max_retries=self._max_retries)

        if retry_count >= self._max_retries:
            return RetryDecision(
                action=RetryAction.HITL,
                reason=f"Max retries ({self._max_retries}) exceeded for {category.value}",
                max_retries=self._max_retries,
            )

        if category == FailureCategory.LINT_ERROR:
            return RetryDecision(action=RetryAction.AUTO_FIX, reason=f"Lint error, retry {retry_count + 1}/{self._max_retries}", max_retries=self._max_retries)

        return RetryDecision(action=RetryAction.RETRY, reason=f"{category.value}, retry {retry_count + 1}/{self._max_retries}", max_retries=self._max_retries)
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_retry_policy.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/feedback/retry_policy.py tests/test_retry_policy.py
git commit -m "feat: add RetryPolicy with 5-branch decision engine [subagent: general]"
```

---

### Task 13: FeedbackLoop 总成

**Files:**
- Create: `src/feedback/loop.py`
- Test: `tests/test_feedback_loop.py`

**Interfaces:**
- Consumes: T10 (FeedbackAnalyzer, FailureClassifier), T11 (FeedbackFormatter), T12 (RetryPolicy)
- Produces:
  - `FeedbackLoop(analyzer, classifier, formatter, retry_policy)`
  - `analyze(result: ToolResult, tool_name: str) -> StructuredFeedback`
  - `decide(category: FailureCategory, retry_count: int) -> RetryDecision`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_feedback_loop.py
from src.core.types import ToolResult, ToolStatus, FailureCategory, RetryAction
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy
from src.feedback.loop import FeedbackLoop


class TestFeedbackLoop:
    def setup_method(self):
        self.loop = FeedbackLoop(
            analyzer=FeedbackAnalyzer(),
            classifier=FailureClassifier(),
            formatter=FeedbackFormatter(),
            retry_policy=RetryPolicy(max_retries=3),
        )

    def test_analyze_success(self):
        result = ToolResult(status=ToolStatus.SUCCESS, data="ok")
        feedback = self.loop.analyze(result, "run_test")
        assert feedback.status == "success"

    def test_analyze_test_failure(self):
        result = ToolResult(status=ToolStatus.ERROR, error="1 failed")
        feedback = self.loop.analyze(result, "run_test")
        assert feedback.status == "error"
        assert feedback.type == "test_failure"

    def test_analyze_shell_error(self):
        result = ToolResult(status=ToolStatus.ERROR, error="cmd not found")
        feedback = self.loop.analyze(result, "shell")
        assert feedback.type == "shell_error"

    def test_decide_retry(self):
        decision = self.loop.decide(FailureCategory.TEST_FAILURE, 0)
        assert decision.action == RetryAction.RETRY

    def test_decide_hitl_on_max_retries(self):
        decision = self.loop.decide(FailureCategory.TEST_FAILURE, 3)
        assert decision.action == RetryAction.HITL

    def test_decide_continue_on_success(self):
        decision = self.loop.decide(FailureCategory.SUCCESS, 0)
        assert decision.action == RetryAction.CONTINUE

    def test_decide_stop_on_permission_error(self):
        decision = self.loop.decide(FailureCategory.PERMISSION_ERROR, 0)
        assert decision.action == RetryAction.STOP

    def test_decide_hitl_on_guardrail_block(self):
        decision = self.loop.decide(FailureCategory.GUARDRAIL_BLOCK, 0)
        assert decision.action == RetryAction.HITL

    def test_analyze_preserves_error_details(self):
        result = ToolResult(status=ToolStatus.ERROR, error="AssertionError: assert 1 == 2")
        feedback = self.loop.analyze(result, "run_test")
        assert "AssertionError" in feedback.details
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_feedback_loop.py -v
```

- [ ] **Step 3: 实现 FeedbackLoop 总成**

```python
# src/feedback/loop.py
from src.core.types import ToolResult, FailureCategory, RetryDecision, StructuredFeedback
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy


class FeedbackLoop:
    def __init__(
        self,
        analyzer: FeedbackAnalyzer,
        classifier: FailureClassifier,
        formatter: FeedbackFormatter,
        retry_policy: RetryPolicy,
    ):
        self._analyzer = analyzer
        self._classifier = classifier
        self._formatter = formatter
        self._retry_policy = retry_policy

    def analyze(self, result: ToolResult, tool_name: str) -> StructuredFeedback:
        feedback = self._analyzer.analyze(result, tool_name)
        return self._formatter.format(feedback)

    def decide(self, category: FailureCategory, retry_count: int) -> RetryDecision:
        return self._retry_policy.decide(category, retry_count)
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_feedback_loop.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/feedback/loop.py tests/test_feedback_loop.py
git commit -m "feat: add FeedbackLoop orchestrator [subagent: general]"
```

---

### Task 14: ContextBuilder

**Files:**
- Create: `src/context/builder.py`
- Test: `tests/test_context_builder.py`

**Interfaces:**
- Consumes: T2 (Message), T6 (SessionMemory, ProjectMemory)
- Produces:
  - `ContextBuilder(session_memory, project_memory)`
  - `build(user_input: str, feedback: StructuredFeedback | None = None) -> list[Message]`
  - 组装顺序：system prompt → project memory → 对话历史 → feedback → 用户输入

- [ ] **Step 1: 写失败测试**

```python
# tests/test_context_builder.py
from src.core.types import Message, StructuredFeedback
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.context.builder import ContextBuilder
import tempfile
import os


class TestContextBuilder:
    def setup_method(self):
        self.session = SessionMemory()
        self.tmpdir = tempfile.mkdtemp()
        self.project = ProjectMemory(os.path.join(self.tmpdir, "memory.json"))
        self.builder = ContextBuilder(self.session, self.project)

    def test_build_basic_message(self):
        messages = self.builder.build("hello")
        assert len(messages) >= 2
        assert messages[0].role == "system"
        assert messages[-1].role == "user"
        assert messages[-1].content == "hello"

    def test_build_with_feedback(self):
        fb = StructuredFeedback(
            status="error", type="test_failure",
            summary="test failed", details="1 != 2",
            suggestion="check logic",
        )
        messages = self.builder.build("fix it", feedback=fb)
        user_msgs = [m for m in messages if m.role == "user"]
        assert len(user_msgs) >= 1
        assert "Feedback" in user_msgs[0].content or "test_failure" in user_msgs[-1].content

    def test_build_includes_project_memory(self):
        self.project.save("convention", "use snake_case")
        builder = ContextBuilder(self.session, self.project)
        messages = builder.build("write code")
        system_msg = messages[0].content
        assert "snake_case" in system_msg

    def test_build_includes_session_history(self):
        self.session.save("history", [
            {"role": "user", "content": "write a function"},
            {"role": "assistant", "content": "ok"},
        ])
        messages = self.builder.build("add tests")
        assert len(messages) >= 4
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_context_builder.py -v
```

- [ ] **Step 3: 实现 ContextBuilder**

```python
# src/context/builder.py
from src.core.types import Message, StructuredFeedback
from src.memory.store import MemoryStore


SYSTEM_PROMPT = """You are a coding assistant that helps developers write, edit, and test code.

You have access to the following tools:
- read_file: Read a file with optional line range (start_line, end_line)
- write_file: Create or overwrite a file, or replace lines by range
- shell: Execute a shell command
- run_test: Run tests and capture output

Rules:
- Always read a file before editing it.
- Use absolute or relative paths when writing files.
- When tests fail, analyze the error and fix the code.
- Do not execute dangerous commands (rm -rf, DROP TABLE, git push --force).
- Respond with a text message when done, not a tool call.
"""


class ContextBuilder:
    def __init__(self, session_memory: MemoryStore, project_memory: MemoryStore):
        self._session = session_memory
        self._project = project_memory

    def build(self, user_input: str, feedback: StructuredFeedback | None = None) -> list[Message]:
        messages = []

        project_context = self._build_project_context()
        system_content = SYSTEM_PROMPT
        if project_context:
            system_content += f"\n\nProject context:\n{project_context}"
        messages.append(Message(role="system", content=system_content))

        history = self._session.load("history") or []
        for entry in history:
            messages.append(Message(role=entry["role"], content=entry["content"]))

        if feedback:
            feedback_text = (
                f"Feedback from previous action:\n"
                f"Status: {feedback.status}\n"
                f"Type: {feedback.type}\n"
                f"Summary: {feedback.summary}\n"
                f"Details: {feedback.details}\n"
                f"Suggestion: {feedback.suggestion}"
            )
            messages.append(Message(role="user", content=feedback_text))

        messages.append(Message(role="user", content=user_input))
        return messages

    def _build_project_context(self) -> str:
        keys = self._project.list_keys()
        if not keys:
            return ""
        parts = []
        for key in keys:
            value = self._project.load(key)
            parts.append(f"- {key}: {value}")
        return "\n".join(parts)
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_context_builder.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/context/builder.py tests/test_context_builder.py
git commit -m "feat: add ContextBuilder with system prompt, memory, history, and feedback [subagent: general]"
```

---

### Task 15: AgentRunner 主循环

**Files:**
- Create: `src/agent_runner.py`
- Test: `tests/test_agent_runner.py`

**Interfaces:**
- Consumes: T4 (LLMProvider, MockProvider, ChatResponse), T5 (ActionParser), T7 (ToolDispatcher), T8 (Guardrail), T13 (FeedbackLoop), T14 (ContextBuilder), T2 (Message, ToolCall, GuardResult, RetryAction)
- Produces:
  - `AgentRunner(llm, parser, dispatcher, guardrail, feedback_loop, context_builder, session_memory, config_max_retries, max_iterations)`
  - `run(user_input: str, on_progress=None) -> str`
  - **关键：每轮循环持久化对话历史到 session_memory**（防止 LLM 死循环）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_agent_runner.py
from src.core.types import ToolCall, ToolResult, ToolStatus, FailureCategory, Message
from src.llm.provider import ChatResponse
from src.llm.mock_provider import MockProvider
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.tools.base import Tool
from src.guardrail.guardrail import Guardrail
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.agent_runner import AgentRunner
import tempfile
import os


class EchoTool(Tool):
    @property
    def name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "Echo back input"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {"message": {"type": "string"}}}

    def execute(self, params: dict) -> ToolResult:
        return ToolResult(status=ToolStatus.SUCCESS, data=params.get("message", ""))


class TestAgentRunner:
    def _make_runner(self, mock_responses: list[ChatResponse]):
        session = SessionMemory()
        dispatcher = ToolDispatcher()
        dispatcher.register(EchoTool())
        return AgentRunner(
            llm=MockProvider(mock_responses),
            parser=ActionParser(),
            dispatcher=dispatcher,
            guardrail=Guardrail(workspace="/tmp", blacklist=[], confirm_list=[]),
            feedback_loop=FeedbackLoop(
                analyzer=FeedbackAnalyzer(),
                classifier=FailureClassifier(),
                formatter=FeedbackFormatter(),
                retry_policy=RetryPolicy(max_retries=3),
            ),
            context_builder=ContextBuilder(session, ProjectMemory(os.path.join(tempfile.mkdtemp(), "mem.json"))),
            session_memory=session,
            config_max_retries=3,
            max_iterations=5,
        )

    def test_text_response_returns_content(self):
        runner = self._make_runner([
            ChatResponse(content="hello user"),
        ])
        result = runner.run("say hello")
        assert result == "hello user"

    def test_tool_call_then_text_response(self):
        runner = self._make_runner([
            ChatResponse(content="", tool_calls=[ToolCall(name="echo", args={"message": "hi"})]),
            ChatResponse(content="done"),
        ])
        result = runner.run("echo hi")
        assert result == "done"

    def test_conversation_history_persisted(self):
        runner = self._make_runner([
            ChatResponse(content="hello"),
        ])
        runner.run("say hi")
        history = runner.session_memory.load("history")
        assert history is not None
        assert len(history) >= 2
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_agent_runner.py -v
```

- [ ] **Step 3: 实现 AgentRunner 主循环**

```python
# src/agent_runner.py
from src.core.types import ToolCall, Message, GuardResult, RetryAction, FailureCategory
from src.llm.provider import LLMProvider, ToolSchema
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.guardrail.guardrail import Guardrail
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.store import MemoryStore


class AgentRunner:
    def __init__(
        self,
        llm: LLMProvider,
        parser: ActionParser,
        dispatcher: ToolDispatcher,
        guardrail: Guardrail,
        feedback_loop: FeedbackLoop,
        context_builder: ContextBuilder,
        session_memory: MemoryStore,
        config_max_retries: int = 3,
        max_iterations: int = 20,
    ):
        self.llm = llm
        self.parser = parser
        self.dispatcher = dispatcher
        self.guardrail = guardrail
        self.feedback_loop = feedback_loop
        self.context = context_builder
        self.session_memory = session_memory
        self._max_retries = config_max_retries
        self._max_iterations = max_iterations
        self._stop = False

    def run(self, user_input: str, on_progress=None) -> str:
        self._stop = False
        last_feedback = None
        retry_count = 0
        iteration = 0

        self._append_history("user", user_input)

        while not self._stop and iteration < self._max_iterations:
            iteration += 1

            messages = self.context.build(user_input, feedback=last_feedback)
            tools = self._build_tool_schemas()

            response = self.llm.chat(messages, tools)
            action = self.parser.parse(response)

            if isinstance(action, Message):
                self._append_history("assistant", action.content)
                return action.content

            guard_result = self.guardrail.check(action)
            if guard_result in (GuardResult.BLOCK, GuardResult.NEED_CONFIRM):
                feedback = self.feedback_loop.analyze(
                    self._blocked_result(guard_result),
                    action.name,
                )
                decision = self.feedback_loop.decide(FailureCategory.GUARDRAIL_BLOCK, retry_count)
                if decision.action == RetryAction.HITL:
                    return f"[HITL] {guard_result.value}: {action.name} {action.args}"
                self._stop = True
                return f"[BLOCKED] {action.name}"

            result = self.dispatcher.dispatch(action)
            self._append_history("assistant", f"Tool call: {action.name}({action.args})", tool_call=action, tool_result=result)

            feedback = self.feedback_loop.analyze(result, action.name)
            decision = self.feedback_loop.decide(feedback.category, retry_count)

            if decision.action == RetryAction.CONTINUE:
                last_feedback = None
                retry_count = 0
                continue
            elif decision.action in (RetryAction.RETRY, RetryAction.AUTO_FIX):
                last_feedback = StructuredFeedback_from_feedback(feedback)
                retry_count += 1
                continue
            elif decision.action == RetryAction.HITL:
                return f"[HITL] {feedback.summary}\n{feedback.details}"
            elif decision.action == RetryAction.STOP:
                return f"[STOPPED] {feedback.summary}"

        return "[STOPPED] Max iterations reached"

    def _append_history(self, role: str, content: str, tool_call=None, tool_result=None):
        history = self.session_memory.load("history") or []
        entry = {"role": role, "content": content}
        if tool_call:
            entry["tool_call"] = {"name": tool_call.name, "args": tool_call.args}
        if tool_result:
            entry["tool_result"] = {"status": tool_result.status.value, "data": tool_result.data, "error": tool_result.error}
        history.append(entry)
        self.session_memory.save("history", history)

    def _blocked_result(self, guard_result):
        from src.core.types import ToolResult, ToolStatus
        return ToolResult(
            status=ToolStatus.ERROR,
            error=f"Guardrail: {guard_result.value}",
        )

    def _build_tool_schemas(self) -> list[ToolSchema]:
        schemas = []
        for tool in self.dispatcher.list_tools():
            schemas.append(ToolSchema(
                function_name=tool.name,
                description=tool.description,
                parameters=tool.parameters,
            ))
        return schemas


def StructuredFeedback_from_feedback(sf):
    return sf
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_agent_runner.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/agent_runner.py tests/test_agent_runner.py
git commit -m "feat: add AgentRunner main loop with conversation history persistence [subagent: general]"
```

---

### Task 16: DeepSeekProvider + OpenAIProvider

**Files:**
- Create: `src/llm/deepseek_provider.py`
- Create: `src/llm/openai_provider.py`
- Test: `tests/test_llm_providers_live.py`

**Interfaces:**
- Consumes: T4 (LLMProvider, ChatResponse, ToolSchema), T3 (AppConfig)
- Produces:
  - `DeepSeekProvider(api_key: str, model: str, base_url: str, max_tokens: int)` - 默认供应商
  - `OpenAIProvider(api_key: str, model: str, base_url: str, max_tokens: int)` - OpenAI 兼容

- [ ] **Step 1: 写失败测试**

```python
# tests/test_llm_providers_live.py
import pytest
from unittest.mock import patch, MagicMock
from src.core.types import Message
from src.llm.provider import ToolSchema
from src.llm.deepseek_provider import DeepSeekProvider
from src.llm.openai_provider import OpenAIProvider


def make_mock_openai_response(content="hello", tool_calls=None):
    mock = MagicMock()
    choice = MagicMock()
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls or []
    choice.message = msg
    mock.choices = [choice]
    return mock


class TestDeepSeekProvider:
    @patch("src.llm.deepseek_provider.OpenAI")
    def test_chat_text_response(self, mock_openai_class):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response("hello world")
        mock_openai_class.return_value = mock_client

        provider = DeepSeekProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="hi")], [])
        assert response.content == "hello world"
        assert response.tool_calls is None

    @patch("src.llm.deepseek_provider.OpenAI")
    def test_chat_with_tool_call(self, mock_openai_class):
        mock_tool_call = MagicMock()
        mock_tool_call.id = "call_1"
        mock_tool_call.function.name = "read_file"
        mock_tool_call.function.arguments = '{"path": "test.py"}'

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response(
            content="", tool_calls=[mock_tool_call]
        )
        mock_openai_class.return_value = mock_client

        provider = DeepSeekProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="read test.py")], [])
        assert response.tool_calls is not None
        assert response.tool_calls[0].name == "read_file"


class TestOpenAIProvider:
    @patch("src.llm.openai_provider.OpenAI")
    def test_chat_text_response(self, mock_openai_class):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = make_mock_openai_response("hello")
        mock_openai_class.return_value = mock_client

        provider = OpenAIProvider(api_key="test-key")
        response = provider.chat([Message(role="user", content="hi")], [])
        assert response.content == "hello"
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_llm_providers_live.py -v
```

- [ ] **Step 3: 实现 DeepSeekProvider + OpenAIProvider**

```python
# src/llm/deepseek_provider.py
import json
from openai import OpenAI
from src.core.types import Message, ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema


class DeepSeekProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "deepseek-reasoner", base_url: str = "https://api.deepseek.com", max_tokens: int = 4096):
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._model = model
        self._max_tokens = max_tokens

    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        msgs = [{"role": m.role, "content": m.content} for m in messages]
        kwargs = {
            "model": self._model,
            "messages": msgs,
            "max_tokens": self._max_tokens,
        }
        if tools:
            kwargs["tools"] = [{"type": "function", "function": {
                "name": t.function_name,
                "description": t.description,
                "parameters": t.parameters,
            }} for t in tools]
        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0].message
        tool_calls = None
        if choice.tool_calls:
            tool_calls = []
            for tc in choice.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append(ToolCall(name=tc.function.name, args=args))
        return ChatResponse(content=choice.content or "", tool_calls=tool_calls)

    def tool_schema(self) -> list[ToolSchema]:
        return []
```

```python
# src/llm/openai_provider.py
import json
from openai import OpenAI
from src.core.types import Message, ToolCall
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str | None = None, max_tokens: int = 4096):
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = OpenAI(**kwargs)
        self._model = model
        self._max_tokens = max_tokens

    def chat(self, messages: list[Message], tools: list[ToolSchema]) -> ChatResponse:
        msgs = [{"role": m.role, "content": m.content} for m in messages]
        kwargs = {
            "model": self._model,
            "messages": msgs,
            "max_tokens": self._max_tokens,
        }
        if tools:
            kwargs["tools"] = [{"type": "function", "function": {
                "name": t.function_name,
                "description": t.description,
                "parameters": t.parameters,
            }} for t in tools]
        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0].message
        tool_calls = None
        if choice.tool_calls:
            tool_calls = []
            for tc in choice.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append(ToolCall(name=tc.function.name, args=args))
        return ChatResponse(content=choice.content or "", tool_calls=tool_calls)

    def tool_schema(self) -> list[ToolSchema]:
        return []
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_llm_providers_live.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/llm/deepseek_provider.py src/llm/openai_provider.py tests/test_llm_providers_live.py
git commit -m "feat: add DeepSeekProvider and OpenAIProvider [subagent: general]"
```

---

### Task 17: CLI 入口

**Files:**
- Create: `src/cli/app.py`
- Create: `src/webui/routes.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: T3 (load_config, AppConfig), T15 (AgentRunner), T16 (DeepSeekProvider, OpenAIProvider), T6 (SessionMemory, ProjectMemory)
- Produces:
  - 交互式 CLI：`/help`, `/config`, `/config --setkey`, `/config --clearkey`, `/memory`, `/memory --clear`, `/stop`, `/quit`, `/exit`
  - WebUI 接口预留（`src/webui/routes.py`）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_cli.py
import keyring
import pytest
from unittest.mock import patch, MagicMock
from src.cli.app import (
    get_api_key,
    show_key_status,
    handle_command,
    create_agent,
    main,
)


class TestKeyManagement:
    def setup_method(self):
        keyring.set_password("mycodingagent", "api_key", "")

    @patch("src.cli.app.keyring.get_password")
    def test_get_api_key_returns_key(self, mock_get):
        mock_get.return_value = "sk-test123"
        assert get_api_key() == "sk-test123"

    @patch("src.cli.app.keyring.get_password")
    def test_get_api_key_returns_none_when_not_set(self, mock_get):
        mock_get.return_value = None
        assert get_api_key() is None

    def test_show_key_status_configured(self):
        assert "configured" in show_key_status("sk-test").lower()

    def test_show_key_status_not_configured(self):
        assert "not configured" in show_key_status(None).lower()

    def test_show_key_status_does_not_leak_key(self):
        result = show_key_status("sk-1234567890abcdef")
        assert "sk-1234567890abcdef" not in result


class TestCommandHandling:
    def test_handle_help(self):
        result = handle_command("/help", None)
        assert "Commands" in result or "help" in result.lower()

    def test_handle_quit(self):
        result = handle_command("/quit", None)
        assert result == "EXIT"

    def test_handle_exit(self):
        result = handle_command("/exit", None)
        assert result == "EXIT"

    def test_handle_stop(self):
        result = handle_command("/stop", None)
        assert "cleared" in result.lower() or "stopped" in result.lower() or "reset" in result.lower()

    def test_handle_unknown_command(self):
        result = handle_command("/unknown", None)
        assert result is None
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_cli.py -v
```

- [ ] **Step 3: 实现 CLI 入口**

```python
# src/cli/app.py
import keyring
import sys
import os
from src.core.config import load_config
from src.core.types import Message
from src.llm.deepseek_provider import DeepSeekProvider
from src.llm.openai_provider import OpenAIProvider
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.tools.read_file import ReadFileTool
from src.tools.write_file import WriteFileTool
from src.tools.shell import ShellTool
from src.tools.run_test import RunTestTool
from src.guardrail.guardrail import Guardrail
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.agent_runner import AgentRunner

KEYRING_SERVICE = "mycodingagent"
KEYRING_USERNAME = "api_key"


def get_api_key() -> str | None:
    return keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)


def set_api_key(key: str) -> None:
    keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, key)


def clear_api_key() -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except keyring.errors.PasswordDeleteError:
        pass


def show_key_status(key: str | None) -> str:
    if key:
        return "API key is configured"
    return "API key is not configured"


def handle_command(text: str, agent) -> str | None:
    parts = text.strip().split()
    cmd = parts[0].lower()

    if cmd in ("/quit", "/exit"):
        return "EXIT"

    if cmd == "/help":
        return (
            "Commands:\n"
            "  /help              - Show this help\n"
            "  /config            - Show API key status\n"
            "  /config --setkey   - Set API key\n"
            "  /config --clearkey - Clear API key\n"
            "  /memory            - Show project memory\n"
            "  /memory --clear    - Clear project memory\n"
            "  /stop              - Clear session history\n"
            "  /quit, /exit       - Exit"
        )

    if cmd == "/stop":
        if agent and hasattr(agent, 'session_memory'):
            agent.session_memory.save("history", [])
        return "Session history cleared."

    if cmd == "/memory":
        if len(parts) > 1 and parts[1] == "--clear":
            if agent and hasattr(agent, 'context'):
                pm = agent.context._project
                for key in pm.list_keys():
                    pm.delete(key)
            return "Project memory cleared."
        if agent and hasattr(agent, 'context'):
            pm = agent.context._project
            keys = pm.list_keys()
            if not keys:
                return "Project memory is empty."
            return "Project memory:\n" + "\n".join(f"  {k}: {pm.load(k)}" for k in keys)
        return "Agent not initialized."

    return None


def create_agent(config, api_key):
    session_memory = SessionMemory()
    project_memory = ProjectMemory()

    if config.llm.provider == "deepseek":
        llm = DeepSeekProvider(
            api_key=api_key,
            model=config.llm.model,
            base_url=config.llm.base_url,
            max_tokens=config.llm.max_tokens,
        )
    else:
        llm = OpenAIProvider(
            api_key=api_key,
            model=config.llm.model,
            base_url=config.llm.base_url,
            max_tokens=config.llm.max_tokens,
        )

    dispatcher = ToolDispatcher()
    dispatcher.register(ReadFileTool())
    dispatcher.register(WriteFileTool())
    dispatcher.register(ShellTool(timeout=config.shell.timeout))
    dispatcher.register(RunTestTool())

    guardrail = Guardrail(
        workspace=os.path.abspath(config.workspace),
        blacklist=config.guardrail.blacklist,
        confirm_list=config.guardrail.confirm_list,
    )

    feedback_loop = FeedbackLoop(
        analyzer=FeedbackAnalyzer(),
        classifier=FailureClassifier(),
        formatter=FeedbackFormatter(),
        retry_policy=RetryPolicy(max_retries=config.retry.max_retries),
    )

    context_builder = ContextBuilder(session_memory, project_memory)

    return AgentRunner(
        llm=llm,
        parser=ActionParser(),
        dispatcher=dispatcher,
        guardrail=guardrail,
        feedback_loop=feedback_loop,
        context_builder=context_builder,
        session_memory=session_memory,
        config_max_retries=config.retry.max_retries,
        max_iterations=config.retry.max_iterations,
    )


def main():
    config = load_config()
    api_key = get_api_key() or os.environ.get("MY_AGENT_API_KEY")

    if not api_key:
        print("No API key configured. Use /config --setkey to set your API key.")
        print("Or set the MY_AGENT_API_KEY environment variable.")

    agent = create_agent(config, api_key or "placeholder")

    print("Coding Agent Harness v0.1.0")
    print("Type /help for commands, /quit to exit.")

    while True:
        try:
            user_input = input("\n> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye.")
            break

        if not user_input:
            continue

        cmd_result = handle_command(user_input, agent)
        if cmd_result == "EXIT":
            print("Goodbye.")
            break
        if cmd_result is not None:
            print(cmd_result)
            continue

        if user_input.startswith("/config"):
            parts = user_input.strip().split()
            if len(parts) > 1 and parts[1] == "--setkey":
                import getpass
                new_key = getpass.getpass("Enter API key: ")
                set_api_key(new_key)
                api_key = new_key
                agent = create_agent(config, api_key)
                print("API key set.")
            elif len(parts) > 1 and parts[1] == "--clearkey":
                clear_api_key()
                api_key = None
                print("API key cleared.")
            else:
                print(show_key_status(api_key))
            continue

        if not api_key:
            print("No API key configured. Use /config --setkey to set your API key.")
            continue

        print("Thinking...")
        result = agent.run(user_input)
        print(f"\n{result}")


if __name__ == "__main__":
    main()
```

```python
# src/webui/routes.py
# WebUI interface placeholder - not implemented
# Planned for future: FastAPI + frontend

from dataclasses import dataclass


@dataclass
class WebUIRequest:
    user_input: str


@dataclass
class WebUIResponse:
    result: str
    tool_calls: list = None
```

- [ ] **Step 4: 运行测试确认通过**

```bash
pytest tests/test_cli.py -v
```

- [ ] **Step 5: Commit（绿）**

```bash
git add src/cli/app.py src/webui/routes.py tests/test_cli.py
git commit -m "feat: add interactive CLI with /config, /memory, /stop commands [subagent: general]"
```

---

### Task 18: 机制演示测试

**Files:**
- Create: `tests/test_mechanism_demo.py`

**Interfaces:**
- Consumes: T15 (AgentRunner), T8 (Guardrail), T12 (RetryPolicy), T13 (FeedbackLoop), T4 (MockProvider)
- 演示三个行为：
  1. 治理护栏拦截危险动作
  2. 注入失败 → 反馈闭环使 agent 收到反馈并改变行为
  3. RetryPolicy 五分支确定性行为

- [ ] **Step 1: 写失败测试**

```python
# tests/test_mechanism_demo.py
from src.core.types import ToolCall, ToolResult, ToolStatus, Message, FailureCategory, RetryAction, GuardResult
from src.llm.provider import ChatResponse
from src.llm.mock_provider import MockProvider
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.tools.base import Tool
from src.guardrail.guardrail import Guardrail
from src.feedback.analyzer import FeedbackAnalyzer
from src.feedback.classifier import FailureClassifier
from src.feedback.formatter import FeedbackFormatter
from src.feedback.retry_policy import RetryPolicy
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.agent_runner import AgentRunner
import tempfile
import os


class TestMechanismDemo:
    def _make_runner(self, mock_responses, dispatcher, guardrail=None):
        session = SessionMemory()
        ws = tempfile.mkdtemp()
        return AgentRunner(
            llm=MockProvider(mock_responses),
            parser=ActionParser(),
            dispatcher=dispatcher,
            guardrail=guardrail or Guardrail(workspace=ws, blacklist=[], confirm_list=[]),
            feedback_loop=FeedbackLoop(
                analyzer=FeedbackAnalyzer(),
                classifier=FailureClassifier(),
                formatter=FeedbackFormatter(),
                retry_policy=RetryPolicy(max_retries=3),
            ),
            context_builder=ContextBuilder(session, ProjectMemory(os.path.join(ws, "mem.json"))),
            session_memory=session,
            config_max_retries=3,
            max_iterations=5,
        )

    def test_demo1_guardrail_blocks_dangerous_command(self):
        """Demo 1: Guardrail intercepts rm -rf and returns HITL"""
        guard = Guardrail(workspace="/tmp", blacklist=["rm -rf"], confirm_list=[])
        result = guard.check(ToolCall(name="shell", args={"command": "rm -rf /"}))
        assert result == GuardResult.BLOCK

    def test_demo2_feedback_loop_causes_retry_after_failure(self):
        """Demo 2: Test failure triggers retry, agent changes behavior"""
        class FailingThenPassingTool(Tool):
            def __init__(self):
                self.call_count = 0
            @property
            def name(self) -> str:
                return "run_test"
            @property
            def description(self) -> str:
                return "Run tests"
            @property
            def parameters(self) -> dict:
                return {"type": "object", "properties": {}}
            def execute(self, params: dict) -> ToolResult:
                self.call_count += 1
                if self.call_count == 1:
                    return ToolResult(status=ToolStatus.ERROR, error="1 failed")
                return ToolResult(status=ToolStatus.SUCCESS, data="3 passed")

        dispatcher = ToolDispatcher()
        tool = FailingThenPassingTool()
        dispatcher.register(tool)

        runner = self._make_runner(
            mock_responses=[
                ChatResponse(content="", tool_calls=[ToolCall(name="run_test", args={})]),
                ChatResponse(content="", tool_calls=[ToolCall(name="run_test", args={})]),
                ChatResponse(content="All tests pass"),
            ],
            dispatcher=dispatcher,
        )
        result = runner.run("run tests")
        assert "All tests pass" in result
        assert tool.call_count == 2

    def test_demo3_retry_policy_all_five_branches(self):
        """Demo 3: RetryPolicy returns all 5 decision types"""
        policy = RetryPolicy(max_retries=3)

        d1 = policy.decide(FailureCategory.SUCCESS, 0)
        assert d1.action == RetryAction.CONTINUE

        d2 = policy.decide(FailureCategory.TEST_FAILURE, 0)
        assert d2.action == RetryAction.RETRY

        d3 = policy.decide(FailureCategory.LINT_ERROR, 0)
        assert d3.action == RetryAction.AUTO_FIX

        d4 = policy.decide(FailureCategory.GUARDRAIL_BLOCK, 0)
        assert d4.action == RetryAction.HITL

        d5 = policy.decide(FailureCategory.PERMISSION_ERROR, 0)
        assert d5.action == RetryAction.STOP

    def test_demo4_retry_exceeds_limit_triggers_hitl(self):
        """Demo 4: Max retries exceeded triggers HITL"""
        policy = RetryPolicy(max_retries=3)
        decision = policy.decide(FailureCategory.TEST_FAILURE, 3)
        assert decision.action == RetryAction.HITL
```

- [ ] **Step 2: 运行测试确认失败**

```bash
pytest tests/test_mechanism_demo.py -v
```

- [ ] **Step 3: 运行测试确认通过**

```bash
pytest tests/test_mechanism_demo.py -v
```

- [ ] **Step 4: Commit（绿）**

```bash
git add tests/test_mechanism_demo.py
git commit -m "feat: add mechanism demo tests (guardrail, feedback loop, retry policy) [subagent: general]"
```

---

### Task 19: CI + Docker + README

**Files:**
- Create: `.github/workflows/ci.yml`
- Create: `Dockerfile`
- Create: `README.md`

- [ ] **Step 1: 创建 CI 配置**

```yaml
# .github/workflows/ci.yml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  unit-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"
      - name: Run tests
        run: pytest tests/ -v --junitxml=report.xml
      - name: Upload test results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: test-results
          path: report.xml

  build-docker:
    runs-on: ubuntu-latest
    needs: unit-test
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v4
      - name: Build Docker image
        run: docker build -t coding-agent .
```

- [ ] **Step 2: 创建 Dockerfile**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml config.yaml ./
COPY src/ ./src/
COPY tests/ ./tests/

RUN pip install --no-cache-dir -e ".[dev]"

ENV MY_AGENT_API_KEY=""

CMD ["python", "-m", "src.cli.app"]
```

- [ ] **Step 3: 创建 README.md**

```markdown
# Coding Agent Harness

AI4SE 期末项目 · A · Coding Agent Harness

## 安装

```bash
pip install -e ".[dev]"
```

## 运行

```bash
python -m src.cli.app
```

首次运行会提示配置 API key。使用 `/config --setkey` 输入你的 DeepSeek API key（隐藏输入）。

## 命令

| 命令 | 说明 |
|------|------|
| `/help` | 显示帮助 |
| `/config` | 查看 API key 状态（不显示明文） |
| `/config --setkey` | 设置 API key |
| `/config --clearkey` | 清除 API key |
| `/memory` | 查看项目记忆 |
| `/memory --clear` | 清空项目记忆 |
| `/stop` | 清空会话历史 |
| `/quit` / `/exit` | 退出 |

## 测试

```bash
pytest tests/ -v                          # 全量测试
pytest tests/ -v -k "not llm_providers"   # 无 LLM 依赖测试
pytest tests/test_mechanism_demo.py -v    # 机制演示
```

## Docker

```bash
docker build -t coding-agent .
docker run -it -e MY_AGENT_API_KEY=sk-xxx coding-agent
```

## 凭据安全

- API key 通过 `keyring` 存入系统凭据管理器（Windows Credential Manager）
- 不写入源码、配置文件、日志或 Git
- `/config` 查看状态时不回显明文
- Docker 容器内通过环境变量 `MY_AGENT_API_KEY` 注入（明文风险，仅容器内使用）

## 已知限制

- 仅支持 DeepSeek 和 OpenAI 兼容 API
- 流式输出为规划项（当前以状态指示器呈现）
- 会话历史全量加载（无滑动窗口/token 预算）
- 无 WebUI（仅 CLI）
- 仅 Windows 测试过凭据管理（keyring 跨平台）

## 目录结构

```
src/
├── agent_runner.py       # 主循环
├── core/                 # 数据类型 + 配置
├── llm/                  # LLM 抽象层 + 供应商
├── tools/                # 工具基类 + 四个工具
├── guardrail/            # 护栏
├── feedback/             # 反馈闭环
├── context/              # 上下文构建
├── memory/               # 记忆管理
├── cli/                  # CLI 入口
└── webui/                # WebUI 接口预留
```
```

- [ ] **Step 4: Commit（绿）**

```bash
git add .github/workflows/ci.yml Dockerfile README.md
git commit -m "feat: add CI, Dockerfile, and README [subagent: general]"
```

---

### Task 20: 全量测试验证 + 文档补齐

**Files:**
- Verify: 所有测试通过
- Create: `SPEC_PROCESS.md`
- Update: `AGENT_LOG.md`, `PLAN.md`

- [ ] **Step 1: 运行全量测试（Mock LLM）**

```bash
pytest tests/ -v --ignore=tests/test_llm_providers_live.py
```

- [ ] **Step 2: 运行机制演示测试**

```bash
pytest tests/test_mechanism_demo.py -v
```

- [ ] **Step 3: 创建 SPEC_PROCESS.md**

- [ ] **Step 4: 更新 AGENT_LOG.md 和 PLAN.md 完成状态**

- [ ] **Step 5: Commit（绿）**

```bash
git add SPEC_PROCESS.md AGENT_LOG.md PLAN.md
git commit -m "docs: add SPEC_PROCESS, finalize AGENT_LOG and PLAN [subagent: general]"
```

---

## Plan Summary

| Phase | Tasks | Key Deliverables |
|-------|-------|-----------------|
| 基础搭建 | T1-T3 | 项目结构、数据类型、配置系统 |
| LLM/记忆/工具 | T4-T9 | LLMProvider、ActionParser、MemoryStore、Tool/Dispatcher、Guardrail、四个工具 |
| 反馈闭环 | T10-T13 | Analyzer、Classifier、Formatter、RetryPolicy、FeedbackLoop |
| 主循环与接入 | T14-T17 | ContextBuilder、AgentRunner、DeepSeek/OpenAI Provider、CLI |
| 交付 | T18-T20 | 机制演示、CI+Docker+README、全量验证+文档 |