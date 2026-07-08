# Coding Agent Harness（编码智能体）

一个交互式终端编码智能体系统。核心等式：**Agent = LLM + Harness**——LLM 只负责决定"下一步做什么"，其余决策封装、工具分发、治理护栏、反馈闭环、上下文管理、记忆持久化全部由 harness 代码实现。

AI4SE 期末项目 · A · Coding Agent Harness

## 安装

需要 Python 3.11+

```bash
git clone https://github.com/szc12888/HarnessNew.git
cd HarnessNew
pip install -e ".[dev]"
```

## 运行

### CLI 模式

```bash
coding-agent
```

或者：

```bash
python -m src.cli.app
```

### WebUI 模式

```bash
coding-agent-web
```

或者：

```bash
python -m src.webui.app
```

浏览器打开 `http://localhost:5000` 即可使用 Web 界面。部署到云端时设置环境变量 `PORT` 指定端口。

首次运行会提示配置 API key。使用 `/config --setkey`（CLI）或在 WebUI 点击「配置」设置你的 DeepSeek API key（隐藏输入，不显示明文）。

### 命令列表

| 命令 | 说明 |
|------|------|
| `/help` | 显示帮助 |
| `/config` | 查看 API key 配置状态（不显示明文） |
| `/config --setkey` | 设置 API key（存入系统凭据管理器） |
| `/config --clearkey` | 清除已存储的 API key |
| `/memory` | 查看项目记忆 |
| `/memory --clear` | 清空项目记忆 |
| `/stop` | 清空会话历史 |
| `/quit` / `/exit` | 退出程序 |

## 测试

```bash
pytest tests/ -v                          # 全量测试（Mock LLM，无需网络）
pytest tests/ -v -k "not llm_providers"   # 跳过 LLM 供应商测试
pytest tests/test_mechanism_demo.py -v    # 机制演示测试
```

## Docker

```bash
docker build -t coding-agent .
# CLI 模式
docker run -it -e MY_AGENT_API_KEY=sk-你的key coding-agent
# WebUI 模式
docker run -p 5000:5000 -e MY_AGENT_API_KEY=sk-你的key coding-agent coding-agent-web
```

## 云部署

项目默认以 WebUI 模式启动（Dockerfile `CMD python -m src.webui.app`，端口 5000）。以下以腾讯云 CVM + Docker 为例：

```bash
# 1. SSH 登录服务器
ssh ubuntu@你的公网IP

# 2. 安装 Docker（如未安装）
sudo apt update && sudo apt install -y docker.io
sudo systemctl enable --now docker

# 3. 拉代码并构建
git clone https://github.com/szc12888/HarnessNew.git
cd HarnessNew
docker build -t coding-agent .

# 4. 运行容器（通过环境变量注入 key）
docker run -d --name coding-agent --restart always \
  -p 5000:5000 -e MY_AGENT_API_KEY=sk-你的key coding-agent
```

在腾讯云控制台开放安全组 5000 端口后，浏览器访问 `http://公网IP:5000` 即可使用。

**也可以在网页端设置 key**：访问 WebUI 后点击「配置」按钮，输入 API Key。keyring 不可用时自动回退到文件存储（`~/.coding_agent_key`，XOR 加密）。

更新代码后重新部署：

```bash
cd HarnessNew && git pull
docker stop coding-agent && docker rm coding-agent
docker build -t coding-agent .
docker run -d --name coding-agent --restart always \
  -p 5000:5000 -e MY_AGENT_API_KEY=sk-你的key coding-agent
```

## 凭据安全

- API key 通过 `keyring` 存入系统凭据管理器（Windows Credential Manager）
- 不写入源码、配置文件、日志或 Git 历史
- `/config` 查看状态时只显示"已配置"或"未配置"，不回显明文
- Docker 容器内 keyring 不可用时，回退使用环境变量 `MY_AGENT_API_KEY`（明文风险，仅限容器内使用）

## 已知限制

- 流式输出为规划项（当前以状态指示器呈现）
- 会话历史全量加载，无滑动窗口 / token 预算
- keyring 凭据管理仅在 Windows 测试过

## 目录结构

```
.
├── .github/workflows/ci.yml   # CI 流水线（unit-test + build-docker）
├── Dockerfile                  # 容器构建
├── README.md                   # 本文件
├── SPEC.md                     # 完整规约文档
├── PLAN.md                     # 实现计划
├── SPEC_PROCESS.md             # 过程文档
├── AGENT_LOG.md                # 智能体协作日志
├── config.yaml                 # 应用配置
├── pyproject.toml              # Python 项目元数据
├── src/
│   ├── agent_runner.py         # Agent 主循环
│   ├── cli/app.py              # 交互式 CLI
│   ├── webui/app.py            # WebUI（Flask，含 /api/chat 等接口）
│   ├── core/
│   │   ├── config.py           # 配置系统
│   │   └── types.py            # 核心数据类型
│   ├── llm/
│   │   ├── provider.py         # LLMProvider 抽象基类
│   │   ├── deepseek_provider.py
│   │   ├── openai_provider.py
│   │   └── mock_provider.py    # Mock LLM（确定性测试用）
│   ├── tools/
│   │   ├── base.py             # Tool 抽象基类
│   │   ├── dispatcher.py       # 工具分发器
│   │   ├── read_file.py
│   │   ├── write_file.py
│   │   ├── shell.py
│   │   └── run_test.py
│   ├── guardrail/
│   │   └── guardrail.py        # 安全护栏
│   ├── feedback/
│   │   ├── analyzer.py         # 反馈分析器
│   │   ├── classifier.py       # 失败分类器
│   │   ├── formatter.py        # 反馈格式化器
│   │   ├── retry_policy.py     # 五分支重试决策引擎
│   │   └── loop.py             # 反馈闭环总成
│   ├── context/
│   │   └── builder.py          # 上下文构建器
│   └── memory/
│       ├── store.py            # MemoryStore 抽象基类
│       ├── session_memory.py   # 会话内存
│       └── project_memory.py   # 持久化项目记忆
└── tests/
    ├── test_infra.py           # 基础设施测试（CI、Dockerfile、README）
    ├── test_agent_runner.py    # Agent 主循环测试
    ├── test_mechanism_demo.py  # 机制演示测试
    └── ...
```