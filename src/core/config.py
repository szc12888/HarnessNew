from pydantic import BaseModel
import yaml
import os

DEFAULT_CONFIG_PATH = "config.yaml"


def _find_config(path: str) -> str:
    """解析配置文件路径：显式传入的路径必须存在，只有默认值才回退包根"""
    if os.path.isfile(path):
        return path
    if path != DEFAULT_CONFIG_PATH:
        raise FileNotFoundError(f"配置文件不存在: {path}")
    pkg_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidate = os.path.join(pkg_dir, "config.yaml")
    if os.path.isfile(candidate):
        return candidate
    return path


class LLMConfig(BaseModel):
    provider: str = "deepseek"
    model: str = "deepseek-v4-flash"
    base_url: str = "https://api.deepseek.com"
    max_tokens: int = 8192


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
    path = _find_config(path)
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return AppConfig(**data)