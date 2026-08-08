import os
from unittest.mock import patch, MagicMock

import pytest

from src.webui.app import create_app

TEST_TOKEN = "test-token-123"


def _headers(**extra):
    """带鉴权 token 的默认请求头，可追加额外头"""
    h = {"X-Auth-Token": TEST_TOKEN}
    h.update(extra)
    return h


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MY_AGENT_API_KEY", raising=False)
    monkeypatch.delenv("WEBUI_HOST", raising=False)
    monkeypatch.setenv("WEBUI_TOKEN", TEST_TOKEN)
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

    def test_index_has_security_headers(self, client):
        # 静态页必须带 CSP 与 X-Frame-Options 头（前端有内联 script/style，需放行 unsafe-inline）
        resp = client.get("/")
        csp = resp.headers.get("Content-Security-Policy")
        assert csp is not None
        assert "default-src 'self'" in csp
        assert resp.headers.get("X-Frame-Options") == "DENY"


class TestHealthRoute:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "ok"


class TestTokenAuth:
    def test_api_without_token_returns_401(self, client):
        resp = client.get("/api/config")
        assert resp.status_code == 401

    def test_api_with_wrong_token_returns_401(self, client):
        resp = client.get("/api/config", headers={"X-Auth-Token": "wrong-token"})
        assert resp.status_code == 401

    def test_api_with_non_ascii_token_returns_401(self, client):
        # compare_digest 对非 ASCII str 抛 TypeError，必须归一为 401 而非 500/异常
        resp = client.get("/api/config", headers={"X-Auth-Token": "tòkén"})
        assert resp.status_code == 401

    def test_api_with_correct_token_allowed(self, client):
        resp = client.get("/api/config", headers=_headers())
        assert resp.status_code == 200

    def test_static_page_does_not_need_token(self, client):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_health_does_not_need_token(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_token_generated_when_env_not_set(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("WEBUI_TOKEN", raising=False)
        monkeypatch.setattr("src.webui.app.get_api_key", lambda: None)
        app = create_app(workspace=str(tmp_path))
        assert app.config["WEBUI_TOKEN"]


class TestDefaultHost:
    def test_main_binds_localhost_by_default(self, monkeypatch):
        import src.webui.app as webui_module
        fake_app = MagicMock()
        fake_app.config = {"WEBUI_TOKEN": "tok"}
        monkeypatch.setattr(webui_module, "create_app", lambda **kw: fake_app)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.delenv("WEBUI_HOST", raising=False)
        monkeypatch.delenv("WEBUI_TOKEN", raising=False)
        webui_module.main()
        fake_app.run.assert_called_once_with(host="127.0.0.1", port=5000)

    def test_main_prints_auto_generated_token_on_stdout(self, monkeypatch, capsys):
        # 新语义：仅当 token 为自动生成（无 WEBUI_TOKEN 环境变量）且监听本机回环地址时打印 token
        import src.webui.app as webui_module
        fake_app = MagicMock()
        fake_app.config = {"WEBUI_TOKEN": "tok-abc"}
        monkeypatch.setattr(webui_module, "create_app", lambda **kw: fake_app)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.delenv("WEBUI_HOST", raising=False)
        monkeypatch.delenv("WEBUI_TOKEN", raising=False)
        webui_module.main()
        out = capsys.readouterr().out
        assert "tok-abc" in out

    def test_main_env_token_does_not_print_token(self, monkeypatch, capsys):
        # 环境变量注入 token 时不得把 token 明文打到 stdout（否则进 Docker/systemd 日志=泄漏）
        import src.webui.app as webui_module
        fake_app = MagicMock()
        fake_app.config = {"WEBUI_TOKEN": "tok-abc"}
        monkeypatch.setattr(webui_module, "create_app", lambda **kw: fake_app)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.delenv("WEBUI_HOST", raising=False)
        monkeypatch.setenv("WEBUI_TOKEN", "tok-abc")
        webui_module.main()
        out = capsys.readouterr().out
        assert "tok-abc" not in out
        assert "WEBUI_TOKEN" in out

    def test_main_env_token_remote_prints_injection_notice(self, monkeypatch, capsys):
        # 远程/Docker 监听 + env 注入 token：打印注入提示，不打印 token 明文
        import src.webui.app as webui_module
        fake_app = MagicMock()
        fake_app.config = {"WEBUI_TOKEN": "tok-abc"}
        monkeypatch.setattr(webui_module, "create_app", lambda **kw: fake_app)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.setenv("WEBUI_HOST", "0.0.0.0")
        monkeypatch.setenv("WEBUI_TOKEN", "tok-abc")
        webui_module.main()
        out = capsys.readouterr().out
        assert "tok-abc" not in out
        assert "WEBUI_TOKEN" in out

    def test_main_warns_when_host_exposed(self, monkeypatch, capsys):
        # 非回环 host 必须有 env token 才允许启动；启动时仍打印暴露警告
        import src.webui.app as webui_module
        fake_app = MagicMock()
        fake_app.config = {"WEBUI_TOKEN": "tok"}
        monkeypatch.setattr(webui_module, "create_app", lambda **kw: fake_app)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.setenv("WEBUI_HOST", "0.0.0.0")
        monkeypatch.setenv("WEBUI_TOKEN", "tok")
        webui_module.main()
        out = capsys.readouterr().out
        assert "暴露到网络" in out

    def test_main_refuses_remote_host_without_token(self, monkeypatch, capsys):
        # 阻断级：非回环 host（公网/容器）且未设置 WEBUI_TOKEN 时必须报错退出，防止无 token 暴露
        import src.webui.app as webui_module
        fake_app = MagicMock()
        fake_app.config = {"WEBUI_TOKEN": "tok"}
        monkeypatch.setattr(webui_module, "create_app", lambda **kw: fake_app)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.delenv("WEBUI_TOKEN", raising=False)
        monkeypatch.setenv("WEBUI_HOST", "0.0.0.0")
        with pytest.raises(SystemExit) as exc:
            webui_module.main()
        assert exc.value.code == 1
        fake_app.run.assert_not_called()
        err = capsys.readouterr().err
        assert "WEBUI_TOKEN" in err


class TestCSRF:
    def test_cross_origin_api_request_rejected(self, client):
        resp = client.post("/api/chat", json={"message": "hi"},
                           headers=_headers(Origin="http://evil.example.com"))
        assert resp.status_code == 403

    def test_same_origin_request_allowed(self, client):
        # 同源：scheme+host+port 全等放行
        h = _headers(Origin="http://localhost:5000")
        h["Host"] = "localhost:5000"
        resp = client.post("/api/chat", json={"message": "hi"}, headers=h)
        assert resp.status_code != 403

    def test_different_port_same_host_rejected(self, client):
        # 端口不同视为跨站（收紧：只比 hostname 会放过 http://localhost:8080）
        h = _headers(Origin="http://localhost:8080")
        h["Host"] = "localhost:5000"
        resp = client.post("/api/chat", json={"message": "hi"}, headers=h)
        assert resp.status_code == 403

    def test_origin_https_via_reverse_proxy_allowed(self, client):
        # 反代场景：浏览器 Origin https，后端经 X-Forwarded-Proto 标记 https、Host 保留原域名，
        # 无显式端口按各自 scheme 默认端口（443）归一后放行
        h = _headers(Origin="https://example.com")
        h["Host"] = "example.com"
        h["X-Forwarded-Proto"] = "https"
        resp = client.post("/api/chat", json={"message": "hi"}, headers=h)
        assert resp.status_code != 403

    def test_text_plain_json_rejected(self, client):
        resp = client.post("/api/chat", data='{"message": "hi"}',
                           content_type="text/plain", headers=_headers())
        assert resp.status_code == 415

    def test_form_post_rejected(self, client):
        resp = client.post("/api/config", data="api_key=sk-x",
                           content_type="application/x-www-form-urlencoded",
                           headers=_headers())
        assert resp.status_code == 415


class TestConfigRoute:
    def test_config_status_not_configured(self, client):
        resp = client.get("/api/config", headers=_headers())
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["configured"] is False
        assert "key" not in data

    def test_config_status_does_not_leak_key(self, client):
        resp = client.get("/api/config", headers=_headers())
        data = resp.get_json()
        body = resp.data.decode()
        assert "sk-" not in body

    def test_config_set_key(self, client, monkeypatch):
        captured = {}
        monkeypatch.setattr("src.webui.app.set_api_key", lambda k: captured.update(key=k))
        resp = client.post("/api/config", json={"api_key": "sk-test-123"}, headers=_headers())
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["configured"] is True


class TestMemoryRoute:
    def test_memory_empty(self, client):
        resp = client.get("/api/memory", headers=_headers())
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["items"] == {}

    def test_memory_clear(self, client):
        resp = client.post("/api/memory/clear", headers=_headers())
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "cleared"


class TestChatRoute:
    def test_chat_without_key_returns_error(self, client):
        resp = client.post("/api/chat", json={"message": "hello"}, headers=_headers())
        assert resp.status_code == 400
        data = resp.get_json()
        assert "error" in data

    def test_chat_with_mock_agent_returns_result(self, app, client):
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent") as mock_create:
                mock_agent = MagicMock()
                mock_agent.run.return_value = "task completed"
                mock_create.return_value = mock_agent
                resp = client.post("/api/chat", json={"message": "write a function"}, headers=_headers())
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["result"] == "task completed"
        mock_agent.run.assert_called_once()

    def test_chat_empty_message_returns_error(self, client):
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            resp = client.post("/api/chat", json={"message": ""}, headers=_headers())
        assert resp.status_code == 400
        assert "error" in resp.get_json()


class TestAgentCreationError:
    def test_chat_reports_agent_creation_error_not_key_missing(self, app, client):
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent", side_effect=RuntimeError("boom")):
                resp = client.post("/api/chat", json={"message": "hi"}, headers=_headers())
        assert resp.status_code == 500
        assert "boom" in resp.get_json()["error"]
        assert "API key" not in resp.get_json()["error"]


class TestStopRoute:
    def test_stop_clears_session(self, client):
        resp = client.post("/api/stop", headers=_headers())
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "stopped"

    def test_stop_calls_agent_stop(self, app, client):
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent") as mock_create:
                mock_agent = MagicMock()
                mock_agent.run.return_value = "done"
                mock_create.return_value = mock_agent
                client.post("/api/chat", json={"message": "hi"}, headers=_headers())
                mock_agent.stop.reset_mock()
                resp = client.post("/api/stop", headers=_headers())
        assert resp.status_code == 200
        mock_agent.stop.assert_called_once()


class TestConfirmFlow:
    def _make_run_side_effect(self):
        def fake_run(message, on_progress=None, on_confirm=None):
            if on_confirm:
                ok = on_confirm("需要确认: git push()。确认执行？")
                return "user-approved" if ok else "user-denied"
            return "done"
        return fake_run

    def test_chat_requires_confirm_then_allows_with_confirm_true(self, app, client):
        fake_run = self._make_run_side_effect()
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent") as mock_create:
                mock_agent = MagicMock()
                mock_agent.run.side_effect = fake_run
                mock_create.return_value = mock_agent

                first = client.post("/api/chat", json={"message": "push"}, headers=_headers())
                assert first.status_code == 200
                d1 = first.get_json()
                assert d1["need_confirm"] is True
                assert "git push" in d1["confirm_message"]
                assert d1["result"] == "user-denied"

                second = client.post("/api/chat",
                                     json={"message": "push", "confirm": True},
                                     headers=_headers())
                assert second.status_code == 200
                d2 = second.get_json()
                assert d2["result"] == "user-approved"
                assert not d2.get("need_confirm")

    def test_chat_confirm_false_or_missing_keeps_denying(self, app, client):
        fake_run = self._make_run_side_effect()
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent") as mock_create:
                mock_agent = MagicMock()
                mock_agent.run.side_effect = fake_run
                mock_create.return_value = mock_agent
                resp = client.post("/api/chat",
                                   json={"message": "push", "confirm": False},
                                   headers=_headers())
        assert resp.status_code == 200
        d = resp.get_json()
        assert d["result"] == "user-denied"
        assert d["need_confirm"] is True

    def test_confirm_consumed_only_once(self, app, client):
        # 竞态修复：pending_confirm 读取+清除必须原子化。顺序模拟并发语义——
        # 第一个 confirm=true 消费 pending 后，第二个 confirm=true 不得再次放行
        fake_run = self._make_run_side_effect()
        with patch("src.webui.app.get_api_key", return_value="sk-mock"):
            with patch("src.webui.app.create_agent") as mock_create:
                mock_agent = MagicMock()
                mock_agent.run.side_effect = fake_run
                mock_create.return_value = mock_agent

                client.post("/api/chat", json={"message": "push"}, headers=_headers())
                first = client.post("/api/chat",
                                    json={"message": "push", "confirm": True},
                                    headers=_headers())
                assert first.get_json()["result"] == "user-approved"

                # pending 已被第一个请求消费：第二个 confirm=true 必须重新进入确认流程
                second = client.post("/api/chat",
                                     json={"message": "push", "confirm": True},
                                     headers=_headers())
                d2 = second.get_json()
                assert d2["result"] == "user-denied"
                assert d2["need_confirm"] is True
