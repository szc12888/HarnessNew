import tempfile
import os
import yaml
import pytest
from src.core.config import load_config


def test_load_config_defaults():
    config = load_config("config.yaml")
    assert config.llm.provider == "deepseek"
    assert config.llm.model == "deepseek-v4-flash"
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
        assert config.llm.model == "gpt-4o"
        assert config.llm.base_url == "https://api.openai.com/v1"
        assert config.llm.max_tokens == 2048
        assert config.workspace == "/tmp"
        assert config.guardrail.blacklist == ["rm"]
        assert config.guardrail.confirm_list == ["git push"]
        assert config.retry.max_retries == 5
        assert config.retry.max_iterations == 10
        assert config.shell.timeout == 60
    finally:
        os.unlink(path)


def test_load_config_explicit_missing_path_raises():
    """显式传入不存在的配置文件应报错，而不是静默回退包根"""
    with pytest.raises(FileNotFoundError):
        load_config("nonexistent_config_xyz.yaml")