import os
import yaml
import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_file(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# CI config
# ---------------------------------------------------------------------------

def test_ci_config_exists():
    ci_path = os.path.join(PROJECT_ROOT, ".github", "workflows", "ci.yml")
    assert os.path.isfile(ci_path), f"ci.yml not found at {ci_path}"


def test_ci_config_is_valid_yaml():
    ci_path = os.path.join(PROJECT_ROOT, ".github", "workflows", "ci.yml")
    content = _read_file(ci_path)
    parsed = yaml.safe_load(content)
    assert isinstance(parsed, dict), "ci.yml must be a valid YAML mapping"


def test_ci_config_has_unit_test_job():
    ci_path = os.path.join(PROJECT_ROOT, ".github", "workflows", "ci.yml")
    parsed = yaml.safe_load(_read_file(ci_path))
    jobs = parsed.get("jobs", {})
    assert "unit-test" in jobs, "ci.yml must contain a 'unit-test' job"
    unit = jobs["unit-test"]
    assert unit.get("runs-on"), "unit-test job must specify runs-on"


def test_ci_config_has_build_docker_job():
    ci_path = os.path.join(PROJECT_ROOT, ".github", "workflows", "ci.yml")
    parsed = yaml.safe_load(_read_file(ci_path))
    jobs = parsed.get("jobs", {})
    assert "build-docker" in jobs, "ci.yml must contain a 'build-docker' job"
    docker_job = jobs["build-docker"]
    assert docker_job.get("runs-on"), "build-docker job must specify runs-on"
    steps = docker_job.get("steps", [])
    assert any("docker" in str(s).lower() for s in steps), \
        "build-docker job must contain a docker-related step"


# 通用要求 §5.6 要求 .gitlab-ci.yml（GitLab CI）也必须包含 unit-test job

def test_gitlab_ci_config_exists():
    ci_path = os.path.join(PROJECT_ROOT, ".gitlab-ci.yml")
    assert os.path.isfile(ci_path), f".gitlab-ci.yml not found at {ci_path}"


def test_gitlab_ci_config_is_valid_yaml():
    ci_path = os.path.join(PROJECT_ROOT, ".gitlab-ci.yml")
    parsed = yaml.safe_load(_read_file(ci_path))
    assert isinstance(parsed, dict), ".gitlab-ci.yml must be a valid YAML mapping"


def test_gitlab_ci_config_has_unit_test_job():
    ci_path = os.path.join(PROJECT_ROOT, ".gitlab-ci.yml")
    parsed = yaml.safe_load(_read_file(ci_path))
    assert "unit-test" in parsed, ".gitlab-ci.yml must contain a 'unit-test' job"
    unit = parsed["unit-test"]
    assert isinstance(unit, dict), "unit-test job must be a mapping"
    assert "script" in unit, "unit-test job must specify a script"


# ---------------------------------------------------------------------------
# Dockerfile
# ---------------------------------------------------------------------------

def test_dockerfile_exists():
    dockerfile_path = os.path.join(PROJECT_ROOT, "Dockerfile")
    assert os.path.isfile(dockerfile_path), f"Dockerfile not found at {dockerfile_path}"


def test_dockerfile_has_from():
    content = _read_file(os.path.join(PROJECT_ROOT, "Dockerfile"))
    assert "FROM" in content, "Dockerfile must contain a FROM instruction"


def test_dockerfile_has_workdir():
    content = _read_file(os.path.join(PROJECT_ROOT, "Dockerfile"))
    assert "WORKDIR" in content, "Dockerfile must contain a WORKDIR instruction"


def test_dockerfile_has_copy():
    content = _read_file(os.path.join(PROJECT_ROOT, "Dockerfile"))
    assert "COPY" in content, "Dockerfile must contain a COPY instruction"


def test_dockerfile_has_pip_install():
    content = _read_file(os.path.join(PROJECT_ROOT, "Dockerfile"))
    assert "pip install" in content, "Dockerfile must contain a RUN pip install instruction"


def test_dockerfile_has_cmd():
    content = _read_file(os.path.join(PROJECT_ROOT, "Dockerfile"))
    assert "CMD" in content, "Dockerfile must contain a CMD instruction"


# ---------------------------------------------------------------------------
# README.md
# ---------------------------------------------------------------------------

def test_readme_exists():
    readme_path = os.path.join(PROJECT_ROOT, "README.md")
    assert os.path.isfile(readme_path), f"README.md not found at {readme_path}"


REQUIRED_SECTIONS = ["安装", "运行", "测试", "docker", "凭据安全", "目录结构"]


@pytest.mark.parametrize("section", REQUIRED_SECTIONS)
def test_readme_has_required_sections(section):
    readme_path = os.path.join(PROJECT_ROOT, "README.md")
    content = _read_file(readme_path).lower()
    assert section in content, f"README.md must contain section '{section}'"