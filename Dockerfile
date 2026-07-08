FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml config.yaml ./
COPY src/ ./src/
COPY tests/ ./tests/
RUN pip install --no-cache-dir -e ".[dev]"
ENV MY_AGENT_API_KEY=""
CMD ["python", "-m", "src.cli.app"]