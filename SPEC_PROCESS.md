# SPEC_PROCESS.md — 规格生成与开发过程记录

> 记录从 brainstorming 到最终交付的完整过程，包含关键决策、迭代、AI 建议接受/拒绝及反思。

---

## 1. 规格生成：Superpowers Brainstorming 技能

### 触发与流程

项目启动时，通过 `superpowers:brainstorming` 技能进行了完整的规格生成：

1. **需求分析**：AI4SE 期末项目要求构建一个 Coding Agent Harness，需自实现 Agent 主循环，六大机制（LLM 访问、工具调用、护栏、反馈闭环、记忆管理、上下文构建）
2. **技术调研**：对比了 LangChain、AutoGen、CrewAI 等框架，决定自实现主循环
3. **用户交互**：逐一确认语言、LLM 供应商、交互模式、分发方式
4. **产出**：SPEC.md（完整规格文档）

### 关键决策

| 决策 | 选项 | 选择 | 理由 |
|------|------|------|------|
| 语言 | Python / TypeScript / Go | Python 3.11+ | 沿用上一项目，生态成熟 |
| 主要贡献 | 反馈闭环 / 多 Agent 协作 / 知识图谱 | 反馈闭环（FeedbackLoop + RetryPolicy） | 自实现反馈机制是核心差异化，有理论深度 |
| 默认 LLM | DeepSeek / OpenAI / Claude | DeepSeek | 成本低，API 兼容 OpenAI，通过 `base_url` 可切换 |
| 交互模式 | CLI / WebUI / 双模式 | 交互式 CLI（rich + prompt_toolkit） | 快速验证，WebUI 接口预留 |
| 分发 | pip / Docker / 二进制 | Docker | 环境一致性，CI 集成友好 |
| 作业类型 | A / B / C | A（独立实现型） | 自实现所有核心机制，不依赖框架 |

### 规划项（不实现）

以下功能在 brainstorming 阶段明确列为规划项，不纳入本次实现范围：
- 流式输出（SSE/WebSocket）
- 滑动窗口 context 管理/token 预算
- 热更新配置
- LINT 自动修复工具
- Anthropic 适配器
- WebUI 前端

---

## 2. 冷启动验证

### 操作

在正式实现前，使用另一个独立 agent（Kimi K2.7 Code）仅凭 SPEC.md + PLAN.md 尝试实现 2-3 个 task，验证文档的完整性和一致性。

### 关键发现

**T4 测试内部矛盾**（本次验证最关键发现）：

- `test_mock_provider_raises_when_exhausted` 期望 `IndexError`（耗尽时抛异常）
- `test_mock_provider_returns_empty_for_no_responses` 期望返回空 `ChatResponse`（空列表返回空响应）
- 实现代码 `MockProvider` 匹配后者（返回空 `ChatResponse`），两个测试无法同时通过

**结论**：删除矛盾测试 `test_mock_provider_raises_when_exhausted`。实现返回空 `ChatResponse` 更合理（避免 LLM 调用方因异常崩溃，让 AgentRunner 主循环通过空响应自然终止）。

### 价值

冷启动验证的价值被证实——一个全新 agent 在 PLAN 给出的测试代码中发现了内部矛盾，而主 agent 在 brainstorming 时默认"测试和实现一致"就通过了。这验证了流程中"冷启动验证必须做"的铁律。

---

## 3. 关键迭代

### 3.1 Tools Merge 问题（T9 → feature/agent-runner）

**问题**：T9（四个具体工具）在独立分支 `feature/tools` 完成，合并到 `feature/agent-runner` 时发生冲突，因为 `feature/agent-runner` 已包含 T7（Tool 基类 + ToolDispatcher）的修改。

**解决**：通过 `git merge feature/tools` 手动解决冲突，确保四个工具文件正确引用 `src.tools.base.Tool`。

**教训**：并行 task 应尽早合并 base 分支，减少后期冲突。

### 3.2 CI Red-Green Pattern 强制

**背景**：上一项目反思中强调"TDD commit 必须拆开（test 一个 + impl 一个）"，即每个 task 的 Step 明确分拆为红（RED）绿（GREEN）两个 commit。

**执行**：
- 每个 task 严格遵循：RED commit（仅测试文件，CI 失败）→ GREEN commit（实现文件，CI 通过）
- CI 配置 `on.push.branches` 从 `[main]` 逐步扩展为 `[main, feature/harness-core]` 最终到 `[main, feature/*]`
- 确保 GitHub Actions 能展示红→绿的可视化过程

**障碍**：T2 时 CI 未触发，因为 `on.push.branches` 只含 `main`。修复后推送成功展示红→绿过程。

### 3.3 Keyring CI 修复

**问题**：`test_cli.py` 的 `setup_method` 中调用 `keyring.set_password()` 在 GitHub Actions headless 环境中失败（无可用的 keyring backend）。

**修复**：commit `63c74d9` 将 `setup_method` 中的 keyring 调用包裹在 `try/except Exception` 中，确保 CI 环境不会因 keyring 不可用而崩溃。

### 3.4 合并策略调整

初始计划使用 `git worktree add` 为每个 task 创建独立工作树，但实际操作中：
- 并行 task 组（T4-T8）各自在独立分支开发
- 后续 task（T14-T17）在同一 `feature/agent-runner` 分支上顺序开发
- 每完成一个 task 即合并到 `feature/harness-core` 或直接在 `feature/agent-runner` 上继续

---

## 4. AI 建议接受 vs 拒绝

### 接受的建议

| 建议 | 来源 | 理由 |
|------|------|------|
| Subagent-driven 开发模式 | `superpowers:subagent-driven-development` | 每个 task 派发独立 subagent，降低上下文污染 |
| 每个 task 后两阶段评审（spec 合规→代码质量） | 上一项目反思 | 保证了代码质量和 spec 一致性 |
| AGENT_LOG 边做边写 | 上一项目反思 | 实时记录，避免事后遗漏 |
| Commit message 标注 `[subagent: general]` | 上一项目反思 | 可追溯每个 task 的 subagent 来源 |
| CI 格式修正为 GitHub Actions | 用户干预 | 适配项目 CI 平台 |
| CI 去掉 `build-docker` job（T1 时） | 用户干预 | 初始阶段无 Dockerfile，job 会失败 |
| Keyring headless 兼容 | Subagent 审查 | `try/except Exception` 包裹 keyring 操作 |

### 拒绝的建议

| 建议 | 来源 | 理由 |
|------|------|------|
| 使用 LangChain AgentExecutor | 调研阶段 | 自实现主循环是作业要求，必须禁用框架 |
| T4 耗尽时抛 `IndexError` | 原始 PLAN 测试 | 返回空 `ChatResponse` 更健壮，避免异常传播 |
| 每个 task 创建独立 worktree | 初期计划 | 操作复杂度高，改为独立分支开发 |
| WebUI 作为本次实现 | brainstorming 讨论 | 明确列为规划项，聚焦 CLI 验证 |

---

## 5. 反思

### 做得好的

1. **冷启动验证**：真正执行了上一个项目的核心教训，发现了 T4 测试矛盾，避免了后续返工
2. **TDD 红绿分离**：每个 task 严格拆分为 RED 和 GREEN 两个 commit，CI 可可视化验证
3. **两阶段评审**：每个 task 完成后 spec 合规 + 代码质量双重审查，6 个 task 发现了 15+ 个问题
4. **文档同步**：AGENT_LOG 和 PLAN.md 实时更新，commit 标注 subagent 来源
5. **反馈闭环实现**：从 FeedbackAnalyzer → FailureClassifier → FeedbackFormatter → RetryPolicy → FeedbackLoop 五个组件，完整实现了自反馈机制

### 可改进的

1. **并行 task 合并时机**：T9（tools）在独立分支完成后才合并到 T17 的分支，导致冲突。应在 T9 完成后立即合并到 feature/harness-core
2. **CI 配置过早**：T1 就创建了 CI 配置，但后续多次修改 branch 触发条件，应该在 T19 统一创建
3. **Keyring 测试耦合**：`test_cli.py` 的 `setup_method` 直接调 keyring 导致 CI 崩溃，应使用 mock 或 skip 装饰器
4. **Plan 文档代码示例**：PLAN.md 中包含大量代码示例，虽便于 agent 理解，但维护成本高，实际代码与 PLAN 示例可能偏离

### 流程总结

```
Brainstorming (superpowers:brainstorming)
    → SPEC.md
    → Planning (superpowers:writing-plans)
        → PLAN.md (20 tasks)
        → 冷启动验证 (另一个 agent)
            → 发现 T4 矛盾 → 修订 SPEC/PLAN
            → Subagent-Driven Development
                → T1-T19 逐一实现 (RED→GREEN→REVIEW)
                → T20 全量验证 + 文档补齐
                    → 147/147 passed
```

### 最终指标

- **测试总数**：147
- **Task 数**：20
- **Commit 数**：50+
- **Subagent 派发次数**：30+
- **文档文件**：SPEC.md, PLAN.md, AGENT_LOG.md, SPEC_PROCESS.md, README.md