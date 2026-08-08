FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml config.yaml ./
COPY src/ ./src/
COPY tests/ ./tests/
RUN pip install --no-cache-dir -e ".[dev]"
ENV MY_AGENT_API_KEY=""
ENV PORT=5000
ENV WEBUI_HOST=0.0.0.0
EXPOSE 5000
CMD ["python", "-m", "src.webui.app"]