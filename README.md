# Coding Agent Harness

An interactive terminal-based coding agent system. Agent = LLM + Harness: the LLM decides what to do next, the harness handles tool dispatch, guardrails, feedback loops, context management, and memory persistence.

## Install

Requires Python 3.11+.

```bash
git clone <repo-url>
cd <project-dir>
pip install -e ".[dev]"
```

## Run

```bash
python -m src.cli.app
```

### Commands

| Command | Description |
|---|---|
| `/help` | Show available commands |
| `/config` | Show current configuration |
| `/config --setkey` | Set API key (stored in system credential manager) |
| `/config --clearkey` | Clear stored API key |
| `/memory` | Show project memory |
| `/memory --clear` | Clear project memory |
| `/stop` | Stop the agent |
| `/quit` | Quit the application |
| `/exit` | Exit the application |

## Test

```bash
pytest tests/ -v
```

## Docker

```bash
docker build -t coding-agent .
docker run -it -e MY_AGENT_API_KEY=sk-xxx coding-agent
```

## Security

API keys are stored via `keyring` (Windows Credential Manager) and never appear in source code, configuration files, logs, or git history. The `/config` command shows only "configured" or "not configured" status — never the plaintext key. In Docker containers where keyring is unavailable, the environment variable `MY_AGENT_API_KEY` is used as a fallback.

## Directory Structure

```
.
├── .github/workflows/ci.yml   # CI pipeline (unit-test + build-docker)
├── Dockerfile                  # Container build
├── README.md                   # This file
├── SPEC.md                     # Full specification
├── PLAN.md                     # Implementation plan
├── config.yaml                 # Application configuration
├── pyproject.toml              # Python project metadata
├── src/
│   ├── agent_runner.py         # Main agent loop
│   ├── cli/app.py              # Interactive CLI
│   ├── core/
│   │   ├── config.py           # Configuration system
│   │   └── types.py            # Core data types
│   ├── llm/
│   │   ├── provider.py         # LLMProvider ABC
│   │   ├── deepseek_provider.py
│   │   ├── openai_provider.py
│   │   └── mock_provider.py    # Deterministic mock for testing
│   ├── tools/
│   │   ├── base.py             # Tool ABC
│   │   ├── dispatcher.py       # ToolDispatcher
│   │   ├── read_file.py
│   │   ├── write_file.py
│   │   ├── shell.py
│   │   └── run_test.py
│   ├── guardrail/
│   │   └── guardrail.py        # Safety guardrails
│   ├── feedback/
│   │   ├── analyzer.py
│   │   ├── classifier.py
│   │   ├── formatter.py
│   │   ├── retry_policy.py     # 5-decision retry engine
│   │   └── loop.py
│   ├── context/
│   │   └── builder.py
│   └── memory/
│       ├── store.py            # MemoryStore ABC
│       ├── session_memory.py
│       └── project_memory.py
└── tests/
    ├── test_infra.py           # Infrastructure tests (CI, Dockerfile, README)
    ├── test_agent_runner.py
    ├── test_llm_providers.py
    ├── test_llm_providers_live.py
    └── ...
```

## Known Limitations

- No streaming output (status indicator + progress callback used instead)
- No sliding window for conversation history
- No WebUI (interface reserved but not implemented)
- keyring integration tested on Windows only