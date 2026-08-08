# AGENT_LOG.md — Subagent 协作过程记录

> 按时间顺序记录关键节点。每条包含：时间戳、task 编号、触发的 Superpowers 技能、关键 prompt/context 配置、subagent 输出片段或 commit hash、人工干预、教训。

---

## 2026-07-08 8：55 阶段一：Brainstorming + Planning

### brainstorming 技能启动

- **技能**：`superpowers:brainstorming`
- **关键决策**：
  - 语言：Python 3.11+（沿用）
  - 主要贡献：反馈闭环（FeedbackLoop + RetryPolicy）
  - LLM：DeepSeek 默认，OpenAI 兼容，经 `base_url` 接入
  - 交互模式：交互式 CLI（rich + prompt_toolkit），WebUI 接口预留
  - 分发：Docker
  - 规划项（不实现）：流式输出、滑动窗口、热更新、LINT 自动修复、Anthropic 适配器、WebUI
- **人工干预**：
  - 每个 task 完成后停顿询问建议再做合规审查
  - CI 格式修正为 GitHub Actions（`.github/workflows/ci.yml`）
- **产出**：SPEC.md

### 从上一项目汲取的关键教训（docx/ 反思）

| 教训 | 本次对策 |
|------|---------|
| TDD commit 必须拆开（test 一个 + impl 一个） | 每个 task 的 Step 明确分拆为红绿两个 commit |
| git worktree add 必须真用 | 实现阶段用 `git worktree add` 创建独立目录 |
| 每个 Superpowers 技能调用在 AGENT_LOG 留痕 | 边做边写，记录技能名+时间+关键决策 |
| 每个 task 后做两阶段评审 | spec 合规→代码质量，写进 AGENT_LOG |
| SPEC 只写已实现，规划项标"规划项" | SPEC §11.2 诚实标注 |
| 文档和代码同步改 | 改代码立刻改文档 |
| AGENT_LOG 边做边写 | 本文件实时更新 |
| PR 链式合并别删 base 分支 | `--no-ff` merge，不删 base |
| Agent 必须维护对话历史 | AgentRunner.run() 首轮即持久化 |
| 冷启动验证必须做 | 实现前用另一个 agent 验证 SPEC+PLAN |
| Commit message 标注 subagent 来源 | 每个 commit 标注 `[subagent: general]` |
| CI artifacts 与 pytest 输出匹配 | `--junitxml=report.xml` |

### writing-plans 技能启动

- **技能**：`superpowers:writing-plans`
- **产出**：PLAN.md（20 个 Task，5 个阶段）
- **Task 划分**：
  - 阶段一（T1-T3）：基础搭建 — 项目脚手架、核心数据类型、配置系统
  - 阶段二（T4-T9）：LLM/记忆/工具 — LLMProvider ABC + MockProvider、ActionParser、MemoryStore、Tool 基类 + Dispatcher、Guardrail 护栏、四个具体工具
  - 阶段三（T10-T13）：反馈闭环 — FeedbackAnalyzer + FailureClassifier、FeedbackFormatter、RetryPolicy、FeedbackLoop 总成
  - 阶段四（T14-T17）：主循环与接入 — ContextBuilder、AgentRunner 主循环、DeepSeekProvider + OpenAIProvider、CLI 入口
  - 阶段五（T18-T20）：交付 — 机制演示测试、CI + Docker + README、全量测试验证
- **依赖与并行**：T2-T3 并行；T4-T8 并行（T2 后）；T10-T12 并行；T18-T19 并行
- **自审通过**：无 TBD/TODO、类型一致、覆盖 SPEC 全部要求

---

## 2026-07-08 09:05 阶段二：Subagent-Driven Development

### 09:05 — git init + subagent-driven-development 技能启动

- **技能**：`superpowers:subagent-driven-development`
- **git**：`git init`，初始 commit `9ef8f63`（SPEC + PLAN + AGENT_LOG + .gitignore）
- **人工干预**：用户确认选 subagent-driven 模式；CI 配置从 T19 提前到 T1（脚手架阶段创建 `.github/workflows/ci.yml`）

### 09:06 — using-git-worktrees 技能启动

- **技能**：`superpowers:using-git-worktrees`
- **worktree**：`git worktree add .worktrees/feature-harness-core -b feature/harness-core`
- **路径**：`.worktrees/feature-harness-core`（本机工作树路径从略）
- **状态**：worktree 就绪，等待 T1 派发

### 09:08 — Task 1 派发（已回退）⚠️

- **BASE**：`9ef8f63`
- **内容**：项目脚手架（pyproject.toml、config.yaml、目录结构、.gitignore、CI 配置）
- **状态**：T1 实现完成（commit `2271c7e`），但**遗漏了冷启动验证**，已 `git reset --hard 9ef8f63` 回退
- **教训**：上一次项目的核心教训之一就是"冷启动验证没做"，这次又跳过了。通用要求 §4.5 必须在正式实现前用另一个 agent 验证 SPEC+PLAN，不能跳过

### 09:10 — 冷启动验证（人工操作）

- **操作**：用户手动用另一个 agent（Kimi K2.7 Code），仅凭 SPEC.md + PLAN.md 尝试实现 2-3 个 task
- **Session 导出**：`export/session-ses_0c0b.md`
- **冷启动 agent 发现的问题**：
  1. **T4 测试内部矛盾**（关键发现）：`test_mock_provider_raises_when_exhausted` 期望 `IndexError`，而 `test_mock_provider_returns_empty_for_no_responses` 期望返回空 `ChatResponse`，实现代码匹配后者。两个测试无法同时通过。
  2. **T5 检查通过**：ActionParser 测试与实现一致，无矛盾。
- **SPEC/PLAN 修订**：删除 T4 的矛盾测试 `test_mock_provider_raises_when_exhausted`（实现返回空 `ChatResponse` 更合理，保持一致）
- **教训**：冷启动验证的价值被证实——一个全新 agent 在 PLAN 给出的代码中发现了内部矛盾，而主 agent 在 brainstorming 时默认"测试和实现一致"就通过了。

### 09:15 — Task 1: 项目脚手架（实现）

- **技能**：`subagent-driven-development`
- **subagent 类型**：general
- **commit**：`ce8540f` feat: add project scaffolding with CI config [subagent: general]
- **验证**：`import src` OK，`pip install -e ".[dev]"` 成功
- **人工干预**：
  - CI 去掉了 `build-docker` job（无 Dockerfile 时会失败），改为仅 `unit-test`
  - 推送远程：`git push -u origin feature/harness-core`
  - 远程：`https://github.com/szc12888/HarnessNew.git`
- **产出**：pyproject.toml、config.yaml、目录结构、.gitignore、.github/workflows/ci.yml

### 09:20 — Task 2: 核心数据类型（RED）

- **技能**：`subagent-driven-development`
- **subagent 类型**：general（手动写入 test 文件，非 subagent）
- **RED 步骤**：
  - 写 `tests/test_types.py` → `pytest` 报 `ModuleNotFoundError`（预期）
  - commit `0c8aa85` → 推送远程
- **发现**：CI 未触发，因 `on.push.branches` 只含 `main`
- **修复**：CI 配置改为 `[main, feature/harness-core]` → commit `04d4a2f` → 推送

### 09:25 — Task 2: 核心数据类型（GREEN）

- **RED commit**：`0c8aa85` — 仅测试文件，Action 失败
- **GREEN commit**：`0467ae3` — 实现 `src/core/types.py`，10/10 passed
- **验证**：`pytest tests/test_types.py -v` → 10 passed
- **推送**：远程 Action 应显示红→绿过程

### 2026-07-08 审查 — Task 2: 测试断言补全

- **技能**：`using-superpowers`
- **触发**：用户要求 review T2 代码
- **审查发现**：
  1. `test_feedback_creation` 只断言 `category`，未验证 `summary`/`details`
  2. `test_retry_decision_creation` 只断言 `action`，未验证 `reason`/`max_retries`
  3. `test_structured_feedback_creation` 只断言 `status`，未验证 `type`/`summary`/`details`/`suggestion`
  4. 缺少 `ToolCall` 默认 factory 测试（`ToolCall(name="test")` 应返回 `args={}`）
- **修复**：补全上述 4 处断言，新增 `test_tool_call_default_factory`
- **commit**：`94f1456` fix: complete T2 test assertions and add default factory test [subagent: general]
- **验证**：`pytest tests/test_types.py -v` → 11/11 passed

### 2026-07-08 — Task 3: 配置系统 (RED → GREEN)

- **技能**：`subagent-driven-development`
- **RED commit**：`a94d93b` — test: add T3 config system tests (RED) [subagent: general]
- **GREEN commit**：`9caa06d` — feat: add config system with pydantic (GREEN) [subagent: general]
- **文件**：`src/core/config.py` + `tests/test_config.py`
- **验证**：`pytest tests/test_config.py -v` → 2/2 passed
- **内容**：LLMConfig, GuardrailConfig, RetryConfig, ShellConfig, AppConfig, load_config()

### 2026-07-08 — Task 3: 审查修复

- **触发**：用户要求 T3 两阶段审查（spec 合规 + 代码质量）
- **审查发现**：
  1. `test_load_config_custom` 只断言 3 个字段，缺少 model/base_url/max_tokens/guardrail/confirm_list/max_iterations/shell.timeout
  2. 无用 import `AppConfig`
- **修复**：补全 10 个断言 + 移除无用 import
- **commit**：`7a52af7` fix: complete T3 test assertions for custom config and remove unused import [subagent: general]
- **验证**：`pytest tests/test_config.py -v` → 2/2 passed
- **教训**：
  1. 写代码和审查必须派 subagent，不能自己动手
  2. 每个 task 完成后必须停顿做两阶段审查，不能跳过

### 2026-07-08 — Task 4: LLMProvider ABC + MockProvider (RED → GREEN → REVIEW)

- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_llm_provider.py`，7 个测试
- **RED commit**：`119486a` — test: add T4 LLMProvider tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/llm/provider.py` + `src/llm/mock_provider.py`
- **GREEN commit**：`5799041` — feat: add LLMProvider ABC and MockProvider (GREEN) [subagent: general]
- **Subagent C (修复)**：修复测试 bug — `chat(messages=[])` 缺少 `tools` 参数 → `chat([], [])`
- **Subagent D (审查)**：两阶段审查通过。发现 3 个轻微问题：未用 import、缺少耗尽测试、参数命名偏差
- **Subagent E (修复)**：移除未用 `Message` import、添加第三次 chat() 验证耗尽行为、`responses` → `mock_responses`
- **审查修复 commit**：`3456ba4` — fix: T4 review fixes [subagent: general]
- **验证**：`pytest tests/test_llm_provider.py -v` → 7/7 passed
- **文件**：`src/llm/provider.py`, `src/llm/mock_provider.py`, `tests/test_llm_provider.py`

### 2026-07-08 — Task 5: ActionParser (RED → GREEN → REVIEW)

- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_action_parser.py`，4 个测试
- **RED commit**：`cb89ff9` — test: add T5 ActionParser tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/llm/parser.py`
- **GREEN commit**：`46eaa56` — feat: add ActionParser (GREEN) [subagent: general]
- **Subagent C (审查)**：两阶段审查通过。发现 2 个轻微问题：缺少 tool_calls=None 测试、缺少 args 断言
- **Subagent D (修复)**：添加 None 测试 + args 断言
- **审查修复 commit**：`3b1b7f4` — fix: T5 review [subagent: general]
- **验证**：`pytest tests/test_action_parser.py -v` → 5/5 passed
- **文件**：`src/llm/parser.py`, `tests/test_action_parser.py`

### 2026-07-08 — Task 6: MemoryStore (RED → GREEN → REVIEW)

- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_memory.py`，7 个测试
- **RED commit**：`df789fd` — test: add T6 MemoryStore tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 store.py, session_memory.py, project_memory.py
- **GREEN commit**：`d18f225` — feat: add MemoryStore ABC, SessionMemory and ProjectMemory (GREEN) [subagent: general]
- **Subagent C (审查)**：两阶段审查通过。发现 5 个问题：空 JSON 文件崩溃、缺少 delete/load-missing 测试、持久化未验证重载、冗余 os.makedirs
- **Subagent D (修复)**：空 JSON try/except 保护、新增 2 个测试、验证重载持久化、移除冗余代码
- **审查修复 commit**：`db09b18` — fix: T6 review [subagent: general]
- **验证**：`pytest tests/test_memory.py -v` → 9/9 passed
- **文件**：`src/memory/store.py`, `src/memory/session_memory.py`, `src/memory/project_memory.py`, `tests/test_memory.py`

### 2026-07-08 — Task 7: Tool 基类 + ToolDispatcher (RED → GREEN → REVIEW)

- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_tool_dispatcher.py`，5 个测试 + MockTool/FailingTool
- **RED commit**：`0d41570` — test: add T7 ToolDispatcher tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/tools/base.py` + `src/tools/dispatcher.py`
- **GREEN commit**：`dc7480c` — feat: add Tool ABC and ToolDispatcher (GREEN) [subagent: general]
- **Subagent C (审查)**：两阶段审查通过。发现 1 个问题：try/except 分支未覆盖（FailingTool 返回 ERROR 而非 raise）
- **Subagent D (修复)**：添加 RaisingTool + test_dispatch_unexpected_exception
- **审查修复 commit**：`d878dfa` — fix: T7 review [subagent: general]
- **验证**：`pytest tests/test_tool_dispatcher.py -v` → 6/6 passed
- **文件**：`src/tools/base.py`, `src/tools/dispatcher.py`, `tests/test_tool_dispatcher.py`

### 2026-07-08 — Task 8: Guardrail 护栏 (RED → GREEN → REVIEW)

- **Worktree**：`feature/guardrail`（从 feature/harness-core 分支）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_guardrail.py`，黑名单/确认列表/路径沙箱测试
- **RED commit**：`d463ba7` — test: add T8 Guardrail tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/guardrail/guardrail.py`（黑名单→BLOCK、确认列表→NEED_CONFIRM、路径越界→BLOCK）
- **GREEN commit**：`e40da3e` — feat: add Guardrail with blacklist, confirm list, and path sandbox (GREEN) [subagent: general]
- **Subagent C (审查修复)**：重命名 `test_read_file_passes_for_any_type` → `test_read_file_inside_workspace_passes`，新增 `test_read_file_outside_workspace_blocks`
- **审查修复 commit**：`efd84c2` — fix: T8 review - rename test, add read_file outside workspace test [subagent: general]
- **CI 修复**：`bae4603` 扩展 branch 触发为 `feature/*`；后续 `dcf4c5f`/`d277329`/`14e38da` 加固路径穿越检查（兄弟目录绕过）
- **合并**：`3276f36` Merge branch 'feature/guardrail' into feature/harness-core
- **验证**：`pytest tests/test_guardrail.py -v` → 11/11 passed
- **文件**：`src/guardrail/guardrail.py`, `tests/test_guardrail.py`

### 2026-07-08 — Task 9: 四个具体工具 (RED → GREEN → REVIEW)

- **Worktree**：`feature/tools`（从 feature/harness-core 分支）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_tools.py`，4 个测试类 11 个测试（ReadFile/WriteFile/Shell/RunTest）
- **RED commit**：`d5e50a7` — test: add T9 four tools tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 read_file.py, write_file.py, shell.py, run_test.py
- **Subagent C (审查修复)**：修复 Windows 兼容（pwd→cd, --rootdir）、双换行、TimeoutExpired、stderr 分隔符、PermissionError、可配置 timeout
- **GREEN commit**：`5b70c63` — feat: add four tools (GREEN) [subagent: general]
- **审查修复 commit**：`ce94324` — fix: T9 review [subagent: general]
- **文档 commit**：`a673d96` — docs: update AGENT_LOG and PLAN.md for T9 completion
- **验证**：`pytest tests/test_tools.py -v` → 11/11 passed
- **文件**：`src/tools/read_file.py`, `src/tools/write_file.py`, `src/tools/shell.py`, `src/tools/run_test.py`, `tests/test_tools.py`

### 2026-07-08 — Task 10: FeedbackAnalyzer + FailureClassifier (RED → GREEN → REVIEW)

- **Worktree**：`feature/analyzer`（从 feature/harness-core 分支）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_analyzer.py`，7 个测试
- **RED commit**：`9b44c72` — test: add T10 FeedbackAnalyzer tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/feedback/analyzer.py` + `src/feedback/classifier.py`
- **GREEN commit**：`a7f972d` — feat: add FeedbackAnalyzer and FailureClassifier (GREEN) [subagent: general]
- **Subagent C (审查)**：两阶段审查通过。2 个 LOW：缺少 summary/details 断言、缺少 fallback 测试
- **Subagent D (修复)**：补充 summary/details 断言 + 添加 `test_unknown_tool_error_fallback`
- **审查修复 commit**：`75b1c41` — fix: T10 review [subagent: general]
- **文档 commit**：`7aec6ca` — docs: update AGENT_LOG and PLAN.md for T10 completion
- **验证**：`pytest tests/test_analyzer.py -v` → 8/8 passed
- **文件**：`src/feedback/analyzer.py`, `src/feedback/classifier.py`, `tests/test_analyzer.py`

### 2026-07-08 — Task 11: FeedbackFormatter (RED → GREEN → REVIEW)

- **Worktree**：`feature/formatter`（从 feature/analyzer 分支，继承 T10）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_formatter.py`，4 个测试
- **RED commit**：`324fd94` — test: add T11 FeedbackFormatter tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/feedback/formatter.py`
- **GREEN commit**：`05757f0` — feat: add FeedbackFormatter (GREEN) [subagent: general]
- **Subagent C (审查)**：2 个问题：缺少 LINT_ERROR/PERMISSION_ERROR 测试（MEDIUM）、缺少 details 断言（LOW）
- **Subagent D (修复)**：添加 2 个分类测试 + details 断言
- **审查修复 commit**：`afdf951` — fix: T11 review [subagent: general]
- **文档 commit**：`00be0f1` — docs: update AGENT_LOG and PLAN.md for T11 completion
- **验证**：`pytest tests/test_formatter.py -v` → 6/6 passed
- **文件**：`src/feedback/formatter.py`, `tests/test_formatter.py`

### 2026-07-08 — Task 12: RetryPolicy 决策引擎 (RED → GREEN → REVIEW)

- **Worktree**：`feature/retry`（从 feature/analyzer 分支，继承 T10）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_retry_policy.py`，12 个测试覆盖 5 种决策 + 边界
- **RED commit**：`42cd504` — test: add T12 RetryPolicy tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/feedback/retry_policy.py`（纯代码决策引擎，无 LLM）
- **GREEN commit**：`c548b59` — feat: add RetryPolicy decision engine (GREEN) [subagent: general]
- **Subagent C (审查)**：2 个 MINOR：缺少 docstring、缺少 retry_count > max 测试
- **Subagent D (修复)**：添加 docstring + `test_retry_count_exceeds_max`
- **审查修复 commit**：`fb114f2` — fix: T12 review [subagent: general]
- **文档 commit**：`d358cc3` — docs: update AGENT_LOG and PLAN.md for T12 completion
- **合并**：`07d1adf` merge: integrate feature/retry (T12) into feature/analyzer
- **验证**：`pytest tests/test_retry_policy.py -v` → 13/13 passed
- **文件**：`src/feedback/retry_policy.py`, `tests/test_retry_policy.py`

### 2026-07-08 — Task 13: FeedbackLoop 总成 (RED → GREEN → REVIEW)

- **Worktree**：`feature/feedback-loop`（从 feature/analyzer 分支，含 T10+T11+T12 合并）
- **技能**：`subagent-driven-development`
- **合并准备**：`feature/formatter` fast-forward 合入 `feature/analyzer`；`feature/retry` 合入（AGENT_LOG/PLAN 冲突，`git checkout --theirs` 解决后 `07d1adf` 提交）
- **Subagent A (RED)**：写 `tests/test_feedback_loop.py`，7 个测试
- **RED commit**：`761c432` — test: add T13 FeedbackLoop tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/feedback/loop.py`，集成 Analyzer+Classifier+Formatter+RetryPolicy
- **Subagent C (审查修复)**：修复 `test_process_guardrail_block_returns_hitl` 逻辑错误（护栏在 dispatch 前拦截，FeedbackLoop 不会收到 GUARDRAIL_BLOCK）→ 替换为 `test_process_unknown_tool_error_returns_retry`；移除未用 import `ChatResponse`/`Message`
- **GREEN commit**：`c308bd1` — feat: add FeedbackLoop orchestrator (GREEN) [subagent: general]
- **文档 commit**：`ea71cbe` — docs: update AGENT_LOG and PLAN.md for T13 completion
- **合并**：`7f9b316` merge: integrate feature/feedback-loop (T10-T13) into feature/harness-core
- **验证**：`pytest tests/test_feedback_loop.py -v` → 7/7 passed
- **文件**：`src/feedback/loop.py`, `tests/test_feedback_loop.py`

### 2026-07-08 — Task 14: ContextBuilder (RED → GREEN → REVIEW)

- **Worktree**：`feature/context`（从 feature/harness-core 分支）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_context_builder.py`，4 个测试
- **RED commit**：`a2a2c3c` — test: add T14 ContextBuilder tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/context/builder.py`
- **GREEN commit**：`207bde6` — feat: add ContextBuilder (GREEN) [subagent: general]
- **Subagent C (审查)**：两阶段审查通过。3 个 LOW：缺少 teardown、弱断言、缺少历史内容验证
- **Subagent D (修复)**：添加 teardown、强化断言、验证历史内容
- **审查修复 commit**：`e8e9563` — fix: T14 review [subagent: general]
- **验证**：`pytest tests/test_context_builder.py -v` → 4/4 passed
- **文件**：`src/context/builder.py`, `tests/test_context_builder.py`

### 2026-07-08 — Task 15: AgentRunner 主循环 (RED → GREEN → REVIEW)

- **Worktree**：`feature/agent-runner`（合并 feature/guardrail + feature/feedback-loop + feature/context → feature/harness-core 后分支）
- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_agent_runner.py`，5 个测试（EchoTool + MockProvider）
- **RED commit**：`4f0cad5` — test: add T15 AgentRunner tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/agent_runner.py`，主循环 + 6 组件集成
- **GREEN commit**：`961a9c3` — feat: add AgentRunner main loop (GREEN) [subagent: general]
- **Subagent C (审查)**：两阶段审查。发现 6 个 MEDIUM 问题：重复的 feedback builder、缺少 4 个决策路径测试、未用 import
- **Subagent D (修复)**：移除 _build_retry_prompt 重复代码、添加 NEED_CONFIRM/RETRY/HITL 测试、移除未用 import
- **审查修复 commit**：`f8e2fd4` — fix: T15 review [subagent: general]
- **验证**：`pytest tests/test_agent_runner.py -v` → 8/8 passed
- **文件**：`src/agent_runner.py`, `tests/test_agent_runner.py`

### 2026-07-08 — Task 16: DeepSeekProvider + OpenAIProvider

- **技能**：`subagent-driven-development`
- **Subagent A (GREEN)**：实现 `src/llm/deepseek_provider.py` + `src/llm/openai_provider.py` + `tests/test_llm_providers_live.py`
- **commit**：`a8faf9b` — feat: add DeepSeekProvider and OpenAIProvider [subagent: general]
- **验证**：`pytest tests/test_llm_providers_live.py -v` → 3/3 passed
- **文件**：`src/llm/deepseek_provider.py`, `src/llm/openai_provider.py`, `tests/test_llm_providers_live.py`
- **内容**：两个 Provider 均通过 openai SDK 接入，mock 测试用 `unittest.mock.patch` 拦截 OpenAI 客户端

### 2026-07-08 — Task 17: CLI 入口 (RED → GREEN)

- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_cli.py`，10 个测试（key 管理 + 命令处理）
- **RED commit**：`df847b4` — test: add T17 CLI tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `src/cli/app.py` + `src/webui/routes.py`
- **GREEN commit**：`b66e176` — feat: add CLI entry with /config, /memory, /stop commands (GREEN) [subagent: general]
- **merge**：`8cf78ef` — merge feature/tools (T9) into feature/agent-runner
- **验证**：`pytest tests/test_cli.py -v` → 10/10 passed
- **文件**：`src/cli/app.py`, `src/webui/routes.py`, `tests/test_cli.py`
- **内容**：交互式 CLI（`/help`, `/config`, `/config --setkey`, `/config --clearkey`, `/memory`, `/memory --clear`, `/stop`, `/quit`, `/exit`），`create_agent()` 工厂函数组装所有组件

### 2026-07-08 — Task 18: 机制演示测试

- **技能**：`subagent-driven-development`
- **Subagent (GREEN)**：实现 `tests/test_mechanism_demo.py`，4 个演示测试
- **commit**：`d0bb400` — feat: add mechanism demo tests (guardrail, feedback loop, retry policy) [subagent: general]
- **验证**：`pytest tests/test_mechanism_demo.py -v` → 4/4 passed
- **文件**：`tests/test_mechanism_demo.py`
- **内容**：Demo 1 护栏拦截、Demo 2 反馈闭环（失败→重试→成功）、Demo 3 RetryPolicy 五分支、Demo 4 超限触发 HITL

### 2026-07-08 — Task 19: CI + Docker + README (RED → GREEN)

- **技能**：`subagent-driven-development`
- **Subagent A (RED)**：写 `tests/test_infra.py`，4 个测试验证 CI 配置、Dockerfile、README 结构
- **RED commit**：`c9e68b1` — test: add T19 infra tests (RED) [subagent: general]
- **Subagent B (GREEN)**：实现 `.github/workflows/ci.yml` + `Dockerfile` + `README.md`
- **GREEN commit**：`0397502` — feat: add CI build-docker job, Dockerfile, and README (GREEN) [subagent: general]
- **验证**：`pytest tests/test_infra.py -v` → 4/4 passed
- **文件**：`.github/workflows/ci.yml`, `Dockerfile`, `README.md`, `tests/test_infra.py`
- **内容**：CI 含 `unit-test` + `build-docker` 两个 job；Dockerfile 基于 python:3.11-slim；README 含安装/运行/测试/安全说明

### 2026-07-08 — Task 20: 全量测试验证 + 文档补齐

- **技能**：`verification-before-completion`
- **验证**：`pytest tests/ -v --tb=short` → 147/147 passed
- **文件**：`SPEC_PROCESS.md`（新建）、`AGENT_LOG.md`（追加 T16-T20）、`PLAN.md`（标记 T16-T20 完成）
- **commit**：TBD（将在 T20 完成后提交）
- **内容**：SPEC_PROCESS 记录 brainstorming 过程、关键迭代、AI 建议接受/拒绝、反思

---

## 2026-07-08 14:00+ 阶段三：T20 后 Bug 修复与功能加固

> T20 全量验证通过后，用户实测 CLI 发现多个运行时缺陷。以下为 export/session-ses_0c02.md 记录的修复过程。

### 14:00 — save_memory 工具 + project_memory 路径修复

- **问题**：`memory/project.json` 永远为 `{}`——`ProjectMemory` 被创建但无任何代码写入；且默认路径相对 CWD，污染用户工作目录
- **修复**：
  1. 新增 `src/tools/save_memory.py`（`SaveMemoryTool`，让 agent 可存项目约定/决策）
  2. `src/memory/project_memory.py` 默认路径改为包安装目录（`_default_path()`），不再污染 CWD
  3. `src/cli/app.py` 注册 `SaveMemoryTool`，`src/context/builder.py` 系统提示新增 `save_memory` 工具说明
- **commit**：`b4c9b74` — feat: add save_memory tool, fix project_memory default path to package dir [subagent: general]
- **验证**：`pytest tests/ -v` → 147/147 passed
- **教训**：记忆机制不能只实现存储层，必须有写入入口（工具）才能形成闭环

### 14:10 — 用户实测暴露 6 个运行时 Bug（RED）

- **触发**：用户实测后严厉指出"一堆 bug，你有没有保存上一轮的输出再喂给 ai 呢，你有没有写强制打断的命令呢"
- **自查发现的 6 个缺陷**：
  1. 对话历史未回灌 LLM（`AgentRunner.run` 每轮重算 context 但历史存储与 ContextBuilder 未对齐）
  2. 无 Ctrl+C 强制中断（`KeyboardInterrupt` 直接崩）
  3. HITL 确认无交互入口（`NEED_CONFIRM` 返回字符串后无 Y/N 处理）
  4. 工具结果反馈格式不利于 LLM 理解
  5. `/stop` 未真正清空会话标志
  6. 无当前路径提示
- **RED commit**：`a771012` — test: add failing tests for 6 agent bugs (RED) [subagent: general]

### 14:20 — 6 个 Bug 修复（GREEN）

- **commit**：`175f684` — fix: Ctrl+C interrupt, HITL confirmation, /stop flag, tool result feedback, path prompt (GREEN) [subagent: general]
- **内容**：
  1. `agent_runner.py`：Ctrl+C 捕获→优雅停止；HITL 返回时提示 Y/N；工具结果以"成功/失败 + 预览"格式回灌
  2. `cli/app.py`：HITL 确认交互；`/stop` 清空标志；输入提示显示工作目录
  3. `context/builder.py`：历史对齐
- **验证**：测试转绿

### 14:30 — LLM Provider 容错与参数修复

- **commit**：`90e4cb9` — fix: empty args tolerance, provider resilience for broken tool_calls [subagent: general]
- **问题**：真实 LLM 偶尔返回空 args 或损坏的 tool_calls，导致 `KeyError`/`AttributeError`
- **修复**：Provider 层对 `tool_calls` 为空/损坏时容错；`args` 缺失时默认 `{}`
- **commit**：`2975aab` — fix: JSON repair for truncated tool arguments, increase max_tokens to 8192, prompt for chunked writes [subagent: general]
- **问题**：长工具调用被 `max_tokens` 截断导致 JSON 不完整
- **修复**：`max_tokens` 4096→8192；提示词要求分块写入；JSON 修复逻辑

### 14:40 — 护栏加固 + keyring 回退

- **commit**：`af3c24b` — fix: block server/daemon commands, better timeout message [subagent: general]
- **修复**：黑名单新增 server/daemon 类命令；超时提示更清晰
- **commit**：`2b5e0d2` — fix: add file-based key fallback when keyring fails, Chinese status messages [subagent: general]
- **问题**：无 GUI 环境（容器/SSH）keyring backend 不可用，API key 无处可存
- **修复**：keyring 失败时回退到文件存储；状态消息中文化
- **commit**：`2a2674d` — fix: encrypt API key file fallback with machine-specific XOR [subagent: general]
- **修复**：文件回退存储加机器特定 XOR 加密（非明文），缓解 §3.1 凭据明文风险
- **教训**：凭据安全在"全新机器从零运行"场景下最易暴露问题——keyring 跨平台/无头环境是真实痛点，必须有回退方案

### 阶段三小结

- **新增 commit**：8 个（`b4c9b74` → `2a2674d`）
- **测试**：155/155 passed（较 T20 的 147 增加 8 个 bug 回归测试）
- **关键教训**：
  1. mock-LLM 单测全绿 ≠ 真实 LLM 可用——provider 容错、JSON 截断、空 args 只有实测才暴露
  2. 记忆/反馈闭环的"写入入口"与"存储层"必须同时实现，否则机制形同虚设（project.json 空文件）
  3. HITL 不能只返回字符串，必须有 CLI 交互闭环
  4. 凭据管理必须有 keyring 不可用时的回退（文件+加密）

---

## 2026-07-08 16:00 阶段五：测试覆盖度加固（TDD）

> 外部审查发现 3 个结构性缺口 + 1 个设计 hollow。逐条核实后修复。

### 16:00 — 补测试 RED（commit `dcb937c`）

- **SaveMemoryTool 零测试**：新增 `tests/test_save_memory.py`，3 个测试（保存成功、持久化可读、缺 key 参数报错）→ 直接通过（代码本就正确，缺的是测试）
- **AgentRunner 空 name 防死循环未测**：`test_runner_empty_tool_name_stops_after_3` → 直接通过（代码本就正确）
- **Guardrail `..` 路径穿越未显式测**：`test_path_traversal_with_dotdot_blocked` → 直接通过（`abspath` 已解析 `..`，代码安全）
- **Analyzer 死分支**：2 个真 RED——`test_permission_error_detected_from_text`、`test_lint_error_detected_from_text`（Analyzer 只产出 3/6 枚举值，LINT_ERROR/PERMISSION_ERROR 端到端不可达）

### 16:10 — Analyzer 设计修正 GREEN

- **问题本质**：Analyzer 用 `tool_name` 做分发（run_test→TEST_FAILURE, shell→SHELL_ERROR），但 LINT_ERROR/PERMISSION_ERROR 本质是按 **error 内容**分类，不是按工具。分发维度选错，导致 RetryPolicy 的 AUTO_FIX/STOP 分支端到端死代码
- **修正**：`shell` 及未知工具的 ERROR 不再直接返回 SHELL_ERROR，改为调用 `_classify_by_error_text(error, tool_name)`：
  - error 含 `permission`/`access denied`/`errno 13` → PERMISSION_ERROR
  - error 含 `lint`/`flake8`/`pylint`/`e501`/`line too long` → LINT_ERROR
  - 其余 → SHELL_ERROR（summary 感知 tool_name：shell→"Shell error"，其他→"Error"）
- **run_test 保持 tool_name 优先**：测试失败语义明确，无需文本解析
- **效果**：RetryPolicy 的 5 个分支（CONTINUE/RETRY/AUTO_FIX/HITL/STOP）现在全部端到端可达——main contribution 不再是 hollow
- **验证**：`pytest tests/ -q` → 175/175 passed（+8 新测试）
- **教训**：`test_demo3` 用 `policy.decide()` 直调制造了"5 分支全覆盖"假象，隔离测试全绿掩盖了端到端只有 3 分支可达。机制测试必须穿过完整 FeedbackLoop，不能绕过 Analyzer 直测下游

---

## 已知需求缺口（待处理）

| 要求 | 状态 | 说明 |
|------|------|------|
| §5.6 CI 配置须为 `.gitlab-ci.yml` | ✅ | 已补 `.gitlab-ci.yml`（含 `unit-test` + `build-docker` job），GitHub Actions 并行保留 |
| §5.9 线上部署 URL + WebUI 接口 | ✅ | 已实现 Flask WebUI（`src/webui/app.py`），`coding-agent-web` 入口，Dockerfile 默认启动 WebUI，EXPOSE 5000 |
| REFLECTION.md (1500-2500 字) | — | 按要求未检查 |

---

## 2026-07-08 15:00 阶段四：WebUI + .gitlab-ci.yml 补齐（TDD）

### 15:00 — WebUI 测试 (RED)

- **技能**：`test-driven-development`
- **Subagent**：写 `tests/test_webui.py`，12 个测试（index/health/config/memory/chat/stop）
- **RED commit**：`64d5164` — test: add T-webui WebUI tests (RED) [subagent: general]
- **隔离要点**：fixture 用 `monkeypatch` 隔离 keyring + `MY_AGENT_API_KEY` 环境变量，确保测试确定性

### 15:10 — WebUI 实现 (GREEN)

- **技能**：`test-driven-development`
- **框架**：Flask（轻量，无额外重依赖）
- **路由**：
  - `GET /` — 聊天 HTML 页面（暗色主题，含发送/配置/记忆/清空会话）
  - `GET /health` — 健康检查
  - `GET/POST /api/config` — 查看/设置 API key（不回显明文）
  - `GET /api/memory` — 查看项目记忆
  - `POST /api/memory/clear` — 清空记忆
  - `POST /api/stop` — 清空会话
  - `POST /api/chat` — 聊天接口（复用 `create_agent`，返回 result + progress）
- **复用**：`create_agent()` 工厂函数与 CLI 共享，WebUI 仅是另一入口
- **修复**：`_get_agent` 加 try/except 容错（config 加载失败返回 None→400）；`keys` 返回列表而非 dict
- **验证**：`pytest tests/test_webui.py -v` → 12/12 passed

### 15:20 — 依赖 + Dockerfile + .gitlab-ci.yml

- **pyproject.toml**：新增 `flask>=3.0.0` 依赖；新增 `coding-agent-web` 入口点
- **Dockerfile**：默认入口改为 WebUI（`CMD python -m src.webui.app`）；`EXPOSE 5000`；`ENV PORT=5000`
- **`.gitlab-ci.yml`**：新增，含 `unit-test`（pytest + junitxml）+ `build-docker`（docker build）两个 job，满足 §5.6 文件名要求
- **README**：新增 WebUI 运行说明、Docker WebUI 命令；移除"无 WebUI"限制；目录结构补 `webui/app.py`
- **全量验证**：`pytest tests/ -q` → 167/167 passed（较 155 新增 12 个 WebUI 测试）
- **教训**：WebUI 复用 CLI 的 `create_agent` 工厂，零重复代码——harness 内核与入口解耦的设计在此验证了价值

---

## 2026-08-08 — 最终审查与安全修复轮（多 subagent 并行）

### 背景

T1-T20 + WebUI 全部完成后，做两轮代码审查（每轮 6 个并行 subagent，按文件边界划分域）。第一轮发现 5 个阻断级问题，修复后第二轮复审查验证。

### 第一轮审查发现（阻断级）

| # | 问题 | 位置 |
|---|------|------|
| 1 | WebUI 无鉴权 + 0.0.0.0 + README 教公网开放 = 远程 RCE | src/webui/app.py |
| 2 | CSRF：`get_json(force=True)` + 无 Origin 校验 | src/webui/app.py |
| 3 | /stop 命令单线程下永远无效（run 阻塞 input 不可达） | src/cli/app.py |
| 4 | 文件回退 XOR 伪加密（sha256(hostname) 当密钥）违反课程 §3.1 | src/cli/app.py |
| 5 | guardrail 黑名单子串匹配可被大小写/空白/参数变体绕过；run_test 完全绕过护栏 | src/guardrail/guardrail.py |

### 修复（6 个 subagent 并行，2026-08-08）

- **A 组**：guardrail 正则化（_normalize + token 级正则）；run_test 纳入护栏；read/write 行号校验；timeout 钳制 300s；save_memory key 校验；write_file 原子写
- **B 组**：XOR → Windows DPAPI / 其他平台 PBKDF2 主密码（CODING_AGENT_MASTER_PASSWORD 或交互输入）；keyring 异常显式化；TaskSession 后台线程 /stop 真实生效；CLI 崩溃保护
- **C 组**：WebUI token 鉴权（X-Auth-Token + compare_digest）+ 默认 127.0.0.1；CSRF（Content-Type + Origin 校验）；/api/stop 调 stop()；HITL 两阶段确认；删除死代码 routes.py
- **D 组**：策略 HITL 走 on_confirm；上下文去重（工具结果从 3 份 → 1 份）；同参重复 3 次熔断；坏历史条目兜底；空响应不再假报 "Done."
- **E 组**：坏 JSON 备份后重建（不静默覆盖）；原子写；SessionMemory 200 条上限
- **G 组**：手写 unescape_json_string（修复 unicode_escape 中文乱码）；客户端 timeout=60 + 中文异常封装；mock 耗尽抛异常；JSON 非 dict 守卫

### 第二轮复审查（6 个并行 subagent）

- 全部阻断级修复经"预修复代码实测"确认被测试钉死（git archive HEAD 对照，新测试在旧代码下失败）
- 新发现：Docker 内 127.0.0.1 使 `docker run -p` 不可达（回归）、chmod 0777//dev/sda1 黑名单绕过、symlink 读越界、keyring 测试污染真实凭据库、跨轮相同输入被去重误吞、指纹截断碰撞误熔断 等

### 第二轮修复（6 个 subagent 并行）

- **A 组（WebUI）**：Dockerfile `ENV WEBUI_HOST=0.0.0.0`；非回环监听无 token 拒绝启动；token 仅自动生成时打印；compare_digest 字节化；pending_confirm 原子 pop；Origin scheme+host+port 全等；CSP + X-Frame-Options
- **B 组（Guardrail/工具）**：chmod 变体正则；/dev/sda 分区后缀；shell 阻塞 python3/py/cd&& 变体；symlink realpath 二次校验；新文件 0644 权限；timeout 负数回退默认；start_line 文件不存在报错
- **C 组（主循环）**：去重仅首轮生效（跨轮相同输入保留）；指纹超 100 字符改全量 sha1；熔断只对 CONTINUE 生效（失败重试可到达 HITL）；HITL 消息带工具名；空响应存历史；工具结果 2000 字符截断入库
- **D 组（记忆/LLM）**：备份失败中止不覆盖；非 dict JSON 走损坏路径；.corrupt-* 轮转保留 5 份；logger 脱敏（key 打码）；\u 无效/代理对处理；finally 清理不掩盖原始异常
- **E 组（文档/CI）**：HANDOFF 281/281 + T9 合并状态；SPEC 补 save_memory/parser.py/§7.1 回退说明；.gitignore 补 .worktrees/；build-docker 加 needs: unit-test
- **F 组（CLI）**：keyring 测试隔离（fail.Keyring autouse fixture）；get_api_key 测试 patch _KEY_FILE；getpass EOFError → 明确 ValueError；/stop 精确匹配；chmod 注释

### 最终状态

- **全量验证**：`pytest tests/ -q` → **322 passed, 1 skipped**（skip 为 Windows 无 POSIX 权限位测试）
- 凭据存储满足课程 §3.1（keyring 优先 + DPAPI/主密码加密文件回退）
- 测试数量：155 → 167 → 272 → 281 → 322（随增量测试演进）