# SPEC: Coding Agent Harness

> AI4SE 期末项目 · A · Coding Agent Harness
>
> 方法论：Superpowers 七步工作流
> 当前阶段：brainstorming 完成，SPEC 产出

---

## 一、问题陈述

构建一个**交互式 Coding Agent Harness**——一个能在终端中以对话方式协助用户完成编码任务的智能体系统。核心等式是 **Agent = LLM + Harness**：LLM 只负责"决定下一步做什么"，其余决策封装、工具分发、治理护栏、反馈闭环、上下文管理、记忆持久化——全部由 harness 代码实现。

**目标用户**：开发者，需要一个可交互、可治理、可验证的终端 coding 助手。

**为什么值得做**：当 LLM 能完成大部分"思考"时，工程师的价值落在 harness 这层工程上。本项目将 LLM 封装为一台稳定可靠的系统，而非仅依赖提示词的脆弱组合。

---

## 二、用户故事

1. **作为开发者**，我希望能用自然语言向 agent 描述编码任务，agent 能自动阅读代码、编写文件、执行 shell 命令、运行测试，并在失败时自主修正。
2. **作为开发者**，我希望在执行危险操作时 agent 能暂停并请求确认，而非直接执行。
3. **作为开发者**，我希望 agent 运行测试失败后能自动分析失败原因、修改代码、重试，最多 N 次，超限后求助于我。
4. **作为开发者**，我希望在 agent 执行过程中能随时 Ctrl+C 中断，重新下达指令。
5. **作为安全敏感的用户**，我希望凭据以安全方式存储，不以明文出现在日志、源码或 Git 中。
6. **作为课程学生**，我需要能用 mock LLM 对 harness 的核心机制做确定性单元测试。

---

## 三、功能规约

### 3.1 交互式 CLI

| 项 | 说明 |
|----|------|
| 输入 | 用户输入自然语言任务指令 |
| 输出 | 工具调用日志 + 状态指示器 + 进度回调 |
| 中断 | Ctrl+C 中断当前操作，回到输入状态 |
| 命令 | `/help`, `/config`, `/config --setkey`, `/config --clearkey`, `/memory`, `/memory --clear`, `/stop`, `/quit`, `/exit` |
| HITL | 危险动作时显示确认提示，用户可选 Y/N |

### 3.2 Agent 主循环

```
while 未停机 and 迭代 < 上限:
    context = ContextBuilder.build(用户输入, 历史, memory, feedback)
    response = LLMProvider.chat(context, tools)
    action = ActionParser.parse(response)
    if action 是文本回复:
        存历史 → 返回文本给用户
    else (ToolCall):
        guard_result = Guardrail.check(action)      # AgentRunner 在 dispatch 前调用
        拦截/需确认 → HITL
        result = ToolDispatcher.dispatch(action)     # 纯执行，不含护栏
        存历史（用户输入、LLM响应、工具调用、工具结果）  # 关键：防止 LLM 死循环
        feedback = FeedbackLoop.analyze(result)
        decision = RetryPolicy.decide(category, retry_count)
        CONTINUE → 清空 feedback 继续
        RETRY → 回灌 feedback 继续
        HITL → 等待用户
        STOP → 停机
```

### 3.3 工具

| 工具 | 功能 | 异常处理 |
|------|------|---------|
| ReadFileTool | 读取文件（路径 + 行范围 start_line/end_line） | 文件不存在 → 错误信息 |
| WriteFileTool | 创建/覆盖文件，或按行区间替换 | 写入失败 → 错误信息 |
| ShellTool | 执行 shell 命令（超时 + cwd） | 超时/非零退出 → 错误信息 |
| RunTestTool | 运行测试命令，捕获 stdout/stderr | 测试失败 → 返回失败详情 |
| SaveMemoryTool | 保存键值对到项目记忆（key ≤128 字符、禁止控制字符） | key 为空/超长/含控制字符或保存失败 → 错误信息 |

每个工具暴露 `name`, `description`, `parameters` (JSON Schema)，`execute(params) → ToolResult`。

### 3.4 治理护栏

| 规则类型 | 说明 | 行为 |
|---------|------|------|
| 黑名单 | `rm -rf`, `DROP TABLE`, `git push --force` 等 | 直接拦截，强制 HITL |
| 确认列表 | `git push`, `npm publish` 等 | 暂停，等待用户确认 |
| 路径围栏 | 仅允许在 workspace 目录内操作 | 路径越界则拦截 |

护栏在 `AgentRunner.run()` 内部、`ToolDispatcher.dispatch()` 调用**之前**由 AgentRunner 单独调用 `Guardrail.check()`。`ToolDispatcher.dispatch()` 本身只负责查找与执行工具，不包含护栏逻辑。

### 3.5 反馈闭环（主要贡献）

```
ToolResult
    ↓
FeedbackAnalyzer.analyze() → Feedback
    ↓
FailureClassifier.classify() → FailureCategory
    ↓
FeedbackFormatter.format() → StructuredFeedback (回灌给 LLM)
    ↓
RetryPolicy.decide(category, retry_count) → RetryDecision
```

**失败分类与决策映射**：

| 类别 | 判定条件 | 策略 |
|------|---------|------|
| TEST_FAILURE | 测试返回非零 | RETRY（最多3次）→ 超限 HITL |
| SHELL_ERROR | 命令执行失败 | RETRY（回灌详情） |
| LINT_ERROR | lint 输出有错误 | AUTO_FIX（当前等同 RETRY：回灌详情由 LLM 修正） |
| GUARDRAIL_BLOCK | 护栏拦截 | HITL（强制人工确认） |
| PERMISSION_ERROR | 无权限 | STOP |
| SUCCESS | 成功 | CONTINUE（清空 feedback，等待 LLM 下一轮自决） |

> **实现说明**：护栏在工具 dispatch 前由 AgentRunner 内联拦截（黑名单直接 BLOCK，确认列表走 `on_confirm` 人工确认），拦截结果**不进入**执行后的 FeedbackLoop，因此生产路径上 `GUARDRAIL_BLOCK` 决策由 AgentRunner 直接映射为 HITL/拦截语义；RetryPolicy 中的 `GUARDRAIL_BLOCK → HITL` 映射保留为统一决策语义（供单元测试与未来将护栏纳入闭环的扩展点）。

**RetryPolicy 决策引擎**：返回五种决策 —— RETRY / AUTO_FIX / HITL / STOP / CONTINUE。纯代码逻辑，不依赖 LLM。每个分支有确定性单元测试覆盖。

### 3.6 上下文构建

`ContextBuilder.build()` 按顺序组装消息：

1. **System Prompt**：角色定义 + 可用工具列表 + 护栏规则
2. **Memory**：从 ProjectMemory 检索的项目级约定和历史决策
3. **Conversation**：当前会话的对话历史（保留最近 200 条，滑动窗口为规划项）
4. **Feedback**：上一轮反馈（仅在 retry 时注入）
5. **User Input**：当前用户输入

### 3.7 记忆管理

| 层级 | 实现 | 内容 |
|------|------|------|
| SessionMemory | 内存中 | 当前会话的对话历史（关键：AgentRunner 每轮存历史） |
| ProjectMemory | JSON 文件持久化 | 项目约定、关键决策、用户偏好 |

`MemoryStore` ABC 抽象，可替换为 SQLite / 向量库。

### 3.8 配置系统

- **格式**：`config.yaml`
- **内容**：LLM 供应商/模型/base_url、token 限制、workspace 路径、护栏规则、retry 策略参数
- **加载**：启动时读取，Pydantic 校验
- **凭据**：API Key 不写入配置文件，通过 `keyring` 从 Windows Credential Manager 加载

---

## 四、非功能性需求

### 4.1 性能

- 文件读写操作 < 100ms（小文件）
- Shell 命令执行可配置超时（默认 30s）
- 流式输出为规划项（当前以状态指示器 + 进度回调呈现）

### 4.2 安全（凭据威胁模型）

| 威胁 | 对策 |
|------|------|
| 凭据硬编码在源码中 | 绝不。API Key 通过 `keyring` 从系统凭据管理器加载 |
| 凭据写入日志 | 日志输出前过滤，替换为 `***` |
| 凭据泄露到 Git | `.env` / `config.yaml` 不含真实 key，加入 `.gitignore` |
| 进程环境可见 | 不通过环境变量传递 key，从 keyring 直接读取（Docker 容器内除外） |
| 首次录入凭据 | 引导用户隐藏输入（`getpass`），存入 keyring |
| 凭据查看/更新/清除 | `/config` 显示"已配置/未配置"，不回显明文；`/config --setkey` 更新；`/config --clearkey` 清除 |
| Docker 容器内凭据 | keyring 不可用时回退环境变量 `MY_AGENT_API_KEY`，README 说明风险 |

### 4.3 可用性

- 清晰的错误提示，不暴露内部异常堆栈
- 首次运行引导配置凭据和 workspace
- 工具调用和结果有日志展示

### 4.4 可观测性

- 工具调用日志（名称 + 参数摘要 + 结果摘要）
- 测试结果摘要展示
- 流式展示为规划项（当前以状态指示器 + 工具调用日志呈现）

---

## 五、系统架构

### 5.1 组件图

```
User (CLI 交互终端)
  │ ▲
  ▼ │
┌──────────────────────────────────────────────────┐
│              AgentRunner (主循环)                   │
│  while not stop and iter < max:                   │
│    context = ContextBuilder.build()                │
│    response = LLMProvider.chat(context)            │
│    action = ActionParser.parse(response)           │
│    guard = Guardrail.check(action)  ← 护栏在 dispatch 前 │
│    result = ToolDispatcher.dispatch(action)        │
│    存对话历史到 SessionMemory  ← 关键：防止死循环   │
│    feedback = FeedbackLoop.analyze(result)         │
│    decision = RetryPolicy.decide(...)              │
│    if should_stop(): break                         │
└──────────────────────────────────────────────────┘
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
LLM     Context   Tool      Guardrail  Feedback
Provider Builder  Dispatcher            Loop
  │         │         │                  │
  ▼         ▼         ▼                  ▼
DeepSeek  Memory   ReadFile          Analyzer
OpenAI   Store   WriteFile         Classifier
(Mock)   ▲        Shell             Formatter
         │        RunTest           RetryPolicy
  ┌──────┴──────┐
  │ SessionMemory │
  │ ProjectMemory │
  └──────────────┘
```

### 5.2 模块结构

```
src/
├── agent_runner.py       # 主循环
├── core/
│   ├── types.py           # 核心数据类型
│   └── config.py          # 配置系统
├── llm/
│   ├── provider.py        # LLMProvider ABC
│   ├── deepseek_provider.py  # DeepSeek 实现（默认）
│   ├── openai_provider.py    # OpenAI 兼容实现
│   ├── mock_provider.py      # Mock LLM（确定性测试）
│   └── parser.py          # ActionParser（解析 LLM 响应 → ToolCall/Message）
├── tools/
│   ├── base.py            # Tool ABC
│   ├── dispatcher.py      # ToolDispatcher
│   ├── read_file.py       # ReadFileTool
│   ├── write_file.py      # WriteFileTool
│   ├── shell.py           # ShellTool
│   ├── run_test.py        # RunTestTool
│   └── save_memory.py     # SaveMemoryTool（项目记忆键值写入）
├── guardrail/
│   └── guardrail.py       # Guardrail
├── feedback/
│   ├── analyzer.py        # FeedbackAnalyzer
│   ├── classifier.py      # FailureClassifier
│   ├── formatter.py       # FeedbackFormatter
│   ├── retry_policy.py    # RetryPolicy（5 种决策）
│   └── loop.py            # FeedbackLoop 总成
├── context/
│   └── builder.py         # ContextBuilder
├── memory/
│   ├── store.py           # MemoryStore ABC
│   ├── session_memory.py  # 会话内存
│   └── project_memory.py  # 持久化 JSON
├── cli/
│   └── app.py             # 交互式 CLI（后台线程 + /stop 中断 + 凭据存取）
└── webui/
    └── app.py             # Flask WebUI（token 鉴权，默认仅本机访问）
```

### 5.3 外部依赖

- **LLM**：DeepSeek API（默认，经 `base_url` 接入）；OpenAI API 兼容；MockProvider（确定性测试）
- **凭据存储**：Windows Credential Manager（via `keyring`）优先；keyring 不可用时回退加密文件——Windows 用 DPAPI（登录凭据保护），其他平台用 PBKDF2 + 主密码（`CODING_AGENT_MASTER_PASSWORD` 环境变量或交互输入）
- **文件系统**：workspace 目录下的文件读写
- **Shell**：系统 shell 执行命令

---

## 六、数据模型

### 核心实体

| 实体 | 关键字段 |
|------|---------|
| ToolCall | name, args |
| ToolResult | status(SUCCESS/ERROR), data, error |
| Feedback | category(FailureCategory), summary, details |
| StructuredFeedback | status, type, summary, details, suggestion |
| RetryDecision | action(RETRY/AUTO_FIX/HITL/STOP/CONTINUE), reason, max_retries |
| Message | role(system/user/assistant/tool), content |

### MemoryStore 模型

- `SessionMemory`：内存中，当前会话对话历史
- `ProjectMemory`：JSON 文件持久化，项目约定/决策/偏好

---

## 七、凭据与分发设计

### 7.1 凭据方案

- **存储**：Windows Credential Manager，通过 `keyring` 库读写（service name: `mycodingagent`）
- **回退**：keyring 失败 → 加密文件（Windows 用 DPAPI / 其他平台 PBKDF2 + 主密码，主密码来自 `CODING_AGENT_MASTER_PASSWORD` 环境变量或交互输入，详见 §5.3）
- **录入**：首次运行引导用户隐藏输入，存入 keyring
- **查看**：`/config` 显示"已配置"或"未配置"，不回显明文
- **更新/清除**：`/config --setkey` / `/config --clearkey`
- **Docker 容器**：keyring 不可用时回退环境变量 `MY_AGENT_API_KEY`，README 说明明文风险
- **威胁模型**：见 §4.2

### 7.2 分发形态

Docker 镜像：`docker build -t coding-agent .` → `docker run -it coding-agent`

### 7.3 目标机器上的 key 配置

- **裸机**：运行后按引导输入，存入系统凭据管理器
- **Docker**：`docker run -e MY_AGENT_API_KEY=sk-xxx coding-agent`，或挂载卷

### 7.4 CI/CD

- **平台**：GitHub Actions
- **配置文件**：`.github/workflows/ci.yml`
- **Job 清单**：

| Job | 触发条件 | 内容 |
|-----|---------|------|
| `unit-test` | 每次 push | `pytest tests/ -v --junitxml=report.xml`；artifacts 上传 `report.xml` |
| `build-docker` | push 到 main | `docker build -t coding-agent .` |

- **关键约束**：
  - `unit-test` job **必须存在**（课程要求 §5 item 6）
  - `pytest` 命令必须生成 `report.xml`（`--junitxml=report.xml`），否则 CI artifacts 声明与实际产出不匹配（上次的坑）
  - 最后一次 CI/CD 执行必须是 pass 状态（课程要求 §5 item 7）
  - Mock LLM 测试**不依赖网络**，CI 环境无需真实 API key

---

## 八、领域与机制设计

### 8.1 领域（Coding）的机制分析

| 机制 | Coding 领域映射 |
|------|----------------|
| 工具 | 读文件、写文件、执行 shell、运行测试 |
| 反馈信号 | 测试结果（pass/fail）、lint 输出、shell 退出码 |
| 危险动作 | rm -rf、删除数据库、git push --force、对外发布 |
| 记忆 | 项目约定、技术栈信息、历史决策 |

### 8.2 重点维度：反馈闭环

选择反馈闭环作为主要贡献，因为：

1. 反馈信号在 coding 领域天然可编码（测试结果、lint 输出、退出码都是结构化的）
2. 基于失败类型的决策树是纯代码逻辑，不依赖 LLM
3. 每一个决策路径（RETRY/CONTINUE/HITL/STOP/AUTO_FIX）都可写确定性单元测试
4. 与课程"机制必须是代码，不能是提示词"的要求最契合

### 8.3 机制编码实现要点

- **FeedbackAnalyzer**：根据 ToolResult.status 和具体输出判定失败类别
- **FailureClassifier**：将 Analyzer 的输出映射到 FailureCategory 枚举
- **FeedbackFormatter**：生成结构化的、LLM 可理解的反馈消息
- **RetryPolicy**：基于 `(category, retry_count)` 的确定性决策函数，5 种决策每个分支有测试覆盖

---

## 九、技术选型与理由

| 层面 | 选型 | 理由 |
|------|------|------|
| 语言 | Python 3.11+ | 生态成熟，pytest+mock 做确定性测试最顺手，rich+prompt_toolkit 终端组合成熟 |
| CLI | `rich` + `prompt_toolkit` | 交互式终端最成熟的 Python 组合 |
| LLM SDK | `openai` 官方 SDK | 同时兼容 DeepSeek（经 `base_url`）和 OpenAI |
| 默认供应商 | DeepSeek（`api.deepseek.com`） | 实际可用，经 `base_url` 接入 |
| 凭据 | `keyring` | 跨平台对接系统凭据管理器 |
| 配置 | `PyYAML` + `pydantic` | 类型安全，schema 校验 |
| 测试 | `pytest` + `unittest.mock` | 标准，MockLLM 方便 |
| 分发 | Docker | 容器化，环境一致 |
| CI | GitHub Actions（`.github/workflows/ci.yml`） | 课程要求；详见图 7.4

---

## 十、验收标准

| 功能 | 验收标准 |
|------|---------|
| 交互式 CLI | 启动→输入任务→看到工具调用日志→Ctrl+C 中断 |
| Agent 主循环 | 用户输入→LLM 调用→工具执行→文本回复→回到等待 |
| 文件读写 | 读取文件/行范围、创建/覆盖/按行替换 |
| Shell 执行 | 执行命令、超时控制、返回结果 |
| 运行测试 | 运行 pytest 并捕获输出 |
| 护栏拦截 | `rm -rf /` 被拦截→触发 HITL 确认 |
| 反馈闭环 | 测试失败→收到反馈→修改代码→重试→最多3次 |
| RetryPolicy | 5 种决策路径（RETRY/CONTINUE/HITL/STOP/AUTO_FIX）各自触发 |
| 凭据安全 | 不入源码、不入 Git、不入日志、查看不显明文 |
| Mock LLM 测试 | 移除真实 LLM，所有核心机制可确定性验证 |
| 机制演示 | 护栏拦截 + 反馈闭环 + RetryPolicy 五分支可复现 |
| 首次运行引导 | 未配 key 时主动引导用户 `/config --setkey` |
| CI/CD | `.github/workflows/ci.yml` 含 `unit-test` job → push 自动运行 → 最后一次 pass；`build-docker` job 构建镜像 |

---

## 十一、风险与规划项

### 11.1 风险

| 风险 | 对策 |
|------|------|
| DeepSeek 消息格式兼容（tool_call_id 要求） | 开局即用 DeepSeek 测试，ContextBuilder 不注入多余 tool 角色消息 |
| 对话历史缺失导致 LLM 死循环 | AgentRunner.run() 首轮实现即持久化对话历史 |
| 文档过度承诺 | SPEC 只写已实现，规划项单独标注 |
| 时间不够 | 六大维度最低实现 + 反馈闭环做深，其余砍掉 |
| CI artifacts 与 pytest 输出不匹配 | `--junitxml=report.xml` 确保产物声明与实际一致（上次的坑） |

### 11.2 规划项（已声明但本次不实现）

以下能力在本次实现中不覆盖，诚实标注以避免文档与代码不符：

| 规划项 | 当前状态 | 后续方向 |
|--------|---------|---------|
| 真正的流式输出（接入 `LLMProvider.stream()`） | 未实现；CLI 用状态指示器 + 进度回调 | 接入 stream()，逐 token 打印 |
| LINT_ERROR 的自动格式化/修复 | `AUTO_FIX` 当前等同 `RETRY`（回灌详情由 LLM 修正） | 接入 lint 工具 + 自动 `format`/`--fix` |
| 会话历史滑动窗口 / token 预算 | `SessionMemory` 历史上限 200 条（保留最近），工具结果全文入历史仍有膨胀风险 | 按 token 预算截断 + 结果摘要 |
| 运行时配置热更新 | 仅 `/config --setkey` 后重建 Agent 间接生效 | 监听配置变更，热替换组件 |
| Anthropic 适配器 | 未实现 | 后续扩展 |