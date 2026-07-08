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