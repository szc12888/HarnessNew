import os
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from src.webui.app import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MY_AGENT_API_KEY", raising=False)
    monkeypatch.setattr("src.webui.app.get_api_key", lambda: None)
    app = create_app(workspace=str(tmp_path))
    app.testing = True
    return app


@pytest.fixture
def client(app):
    return app.test_client()


class TestIndexRoute:
    def test_get_index_returns_html(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert b"Coding Agent" in resp.data

    def test_index_has_chat_form(self, client):
        resp = client.get("/")
        assert b"message" in resp.data.lower()


class TestHealthRoute:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "ok"


class TestConfigRoute:
    def test_config_status_not_configured(self, client):
        resp = client.get("/api/config")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["configured"] is False
        assert "key" not in data

    def test_config_status_does_not_leak_key(self, client):
        resp = client.get("/api/config")
        data = resp.get_json()
        body = resp.data.decode()
        assert "sk-" not in body

    def test_config_set_key(self, client, monkeypatch):
        captured = {}
        monkeypatch.setattr("src.webui.app.set_api_key", lambda k: captured.update(key=k))
        resp = client.post("/api/config", json={"api_key": "sk-test-123"})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["configured"] is True


class TestMemoryRoute:
    def test_memory_empty(self, client):
        resp = client.get("/api/memory")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["items"] == {}

    def test_memory_clear(self, client):
        resp = client.post("/api/memory/clear")
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "cleared"


class TestChatRoute:
    def test_chat_without_key_returns_error(self, client):
        resp = client.post("/api/chat", json={"message": "hello"})
        assert resp.status_code == 400
        data = resp.get_json()
        assert "error" in data

    def test_chat_with_mock_agent_returns_result(self, app, client):
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent") as mock_create:
                mock_agent = MagicMock()
                mock_agent.run.return_value = "task completed"
                mock_create.return_value = mock_agent
                resp = client.post("/api/chat", json={"message": "write a function"})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["result"] == "task completed"
        mock_agent.run.assert_called_once()

    def test_chat_empty_message_returns_error(self, client):
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            resp = client.post("/api/chat", json={"message": ""})
        assert resp.status_code == 400
        assert "error" in resp.get_json()


class TestStopRoute:
    def test_stop_clears_session(self, client):
        resp = client.post("/api/stop")
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "stopped"
