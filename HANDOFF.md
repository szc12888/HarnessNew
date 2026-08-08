# Coding Agent Harness — 项目交接文档

> 用于新对话中重建上下文。**在开始任何工作前，请先完整阅读本文档。**

---

## 一、项目概述

**项目类型**：AI4SE 期末项目 · A · Coding Agent Harness  
**方法**：Superpowers 七步工作流  
**核心等式**：Agent = LLM (DeepSeek) + Harness (自实现主循环 + 六大机制)  
**主要贡献**：反馈闭环（FeedbackLoop + RetryPolicy）  
**技术栈**：Python 3.11+, openai SDK, rich + prompt_toolkit, keyring, PyYAML + pydantic, pytest, Docker  
**默认 LLM 供应商**：DeepSeek（经 `base_url: https://api.deepseek.com` 接入）  
**分发**：Docker  
**CI**：GitHub Actions（`.github/workflows/ci.yml`，触发条件 `main + feature/* + PR`）  
**远程仓库**：`https://github.com/szc12888/HarnessNew.git`

---

## 二、课程要求摘要

### 2.1 硬性约束

| 约束 | 来源 |
|------|------|
| 自实现 Agent 主循环，禁用 LangChain AgentExecutor / AutoGen / CrewAI | A 文件 §A.4 |
| 机制必须是代码，不能是提示词 | A 文件 §A.4 |
| 所有核心机制用 Mock LLM 做确定性单元测试 | A 文件 §A.4 |
| TDD 强制：先红、再绿、再重构 | 通用要求 §3.6 |
| 凭据绝不硬编码/提交 Git，通过 keyring 存储 | 通用要求 §3.1 |
| 六维度最低实现 + 一个维度做深（反馈闭环） | A 文件 §A.3 |
| `.github/workflows/ci.yml`，必须包含 `unit-test` job | 通用要求 §5 |
| 冷启动验证：用另一个 agent 验证 SPEC+PLAN | 通用要求 §4.5 |

### 2.2 工作流纪律

- 每个 task **派独立 subagent** 完成（RED/GREEN/REVIEW 各不同 subagent）
- TDD 红绿 commit 分开，分别推送触发 CI
- 每个 task 完成后：**停顿 → 两阶段审查（spec 合规 + 代码质量）**
- 开新 worktree 第一件事：**改 CI 配置为 `feature/*`**
- git worktree 每个独立模块一个分支，最后 PR 合并
- AGENT_LOG 边做边写
- Commit message 标注 `[subagent: general]`

---

## 三、Task 进度总览

### 已完成 ✅

| 阶段 | Task | 内容 | 分支 | 核心文件 |
|------|------|------|------|---------|
| 一 | T1-T7 | 基础设施 | `feature/harness-core` | types.py, config.py, provider.py, mock_provider.py, parser.py, store.py, session_memory.py, project_memory.py, base.py, dispatcher.py |
| 二 | T8 | Guardrail 护栏 | `feature/guardrail` | guardrail.py |
| 二 | T9 | 四个具体工具 | `feature/tools` | read_file.py, write_file.py, shell.py, run_test.py |
| 三 | T10 | FeedbackAnalyzer + Classifier | `feature/analyzer` | analyzer.py, classifier.py |
| 三 | T11 | FeedbackFormatter | `feature/formatter` | formatter.py |
| 三 | T12 | RetryPolicy 决策引擎 | `feature/retry` | retry_policy.py |
| 三 | T13 | FeedbackLoop 总成 | `feature/feedback-loop` | loop.py |
| 四 | T14 | ContextBuilder | `feature/context` | builder.py |
| 四 | T15 | AgentRunner 主循环 | `feature/agent-runner` | agent_runner.py |

**T15 已合并所有依赖**（T8→T13→T14→feature/harness-core），`feature/agent-runner` 是全量代码分支。

**T16-T20 亦已完成**（见下），最终审查与修复（2026-08-08）后全量 322/322 测试通过（1 skipped 为 Windows 无 POSIX 权限位的既有跳过）。

### 已完成的后续 Task

| Task | 内容 | 核心文件 |
|------|------|---------|
| T16 | DeepSeekProvider + OpenAIProvider | deepseek_provider.py, openai_provider.py |
| T17 | CLI 入口（rich + prompt_toolkit） | cli/app.py |
| T18 | 机制演示测试 | test_mechanism_demo.py |
| T19 | CI + Docker + README | ci.yml, Dockerfile, README.md |
| T20 | 全量测试验证 | tests/（322 passed, 1 skipped） |
| 附加 | Flask WebUI（§5.6/§5.9） | webui/app.py, .gitlab-ci.yml |

### 交付物

| 交付物 | 状态 |
|--------|------|
| `SPEC.md` | ✅ |
| `PLAN.md` | ✅ |
| `SPEC_PROCESS.md` | ✅ |
| `AGENT_LOG.md` | ✅ 持续更新 |
| `REFLECTION.md` | ✅（个人反思部分待本人补完） |
| `README.md` | ✅ |
| 完整源代码 + commit/PR 历史 | ✅ T1-T20 完成 |
| 机制演示 | ✅ T18 |
| CI 配置 | ✅ GitHub Actions + GitLab CI |
| `Dockerfile` | ✅ |

---

## 四、Git 分支与 Worktree

| 分支 | Worktree 路径 | 任务 | 已合并到 base |
|------|-------------|------|-------------|
| `feature/harness-core` | `.worktrees/feature-harness-core` | T1-T7 | — |
| `feature/guardrail` | `.worktrees/feature-guardrail` | T8 | ✅ → feature/harness-core |
| `feature/tools` | `.worktrees/feature-tools` | T9 | ✅ 已合并（8cf78ef） |
| `feature/analyzer` | `.worktrees/feature-analyzer` | T10+T11+T12 | ✅ (含 T11+T12 merge) |
| `feature/formatter` | `.worktrees/feature-formatter` | T11 | ✅ → feature/analyzer |
| `feature/retry` | `.worktrees/feature-retry` | T12 | ✅ → feature/analyzer |
| `feature/feedback-loop` | `.worktrees/feature-feedback-loop` | T13 | ✅ → feature/harness-core |
| `feature/context` | `.worktrees/feature-context` | T14 | ✅ → feature/harness-core |
| **`feature/agent-runner`** | `.worktrees/feature-agent-runner` | **T15（全量）** | ✅ → main（T15 后为主分支，现已并入 main） |

**T16 起从 `feature/agent-runner` 分支开 worktree；当前已在 main 直接开发，不再新建 worktree（`.worktrees/` 为历史遗留）。**

---

## 五、关键文件位置

| 文件 | 路径 |
|------|------|
| 课程要求 | `AI4SE_Final_Project_通用要求.md`、`AI4SE_Final_Project_A_Coding_Agent_Harness.md` |
| 设计文档 | `SPEC.md` |
| 实现计划 | `PLAN.md` |
| 过程日志 | `AGENT_LOG.md` |
| 当前开发方式 | 直接在 `main` 开发（`.worktrees/` 为历史遗留，不再使用） |
| 远程仓库 | `https://github.com/szc12888/HarnessNew.git` |
| 主仓库 | 本仓库根目录 |

---

## 六、重要教训

| # | 教训 | 对策 |
|---|------|------|
| 1 | 开新 worktree 第一件事改 CI 为 `feature/*` | 已写入纪律 |
| 2 | 每个 task 派独立 subagent（RED/GREEN/REVIEW 不同 subagent） | 正在遵守 |
| 3 | TDD 红绿 commit 分开推送 | 正在遵守 |
| 4 | 每个 task 完成后停顿做两阶段审查 | 正在遵守 |
| 5 | 合并前做全量审查（发现过 Guardrail 路径穿越 HIGH 漏洞） | 已修复 |
| 6 | 冷启动验证必须做（发现过 T4 测试矛盾） | 已做 |
| 7 | `feature/tools` (T9) 曾未合并到 feature/harness-core | ✅ 已合并（8cf78ef） |
| 8 | 当前 322/322 测试全部通过（Mock LLM；1 skipped 为 Windows 权限位测试） | ✅ |
| 9 | 未合入 feature/harness-core 的只有 T9（tools 分支） | ✅ 已合并（8cf78ef） |
| 10 | 最终审查发现 WebUI 无鉴权 RCE、guardrail 黑名单可绕过、XOR 伪加密等阻断级问题 | ✅ 已修复（2026-08-08，两轮审查+修复，全量 322 测试通过） |