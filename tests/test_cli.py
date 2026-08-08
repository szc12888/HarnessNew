import base64
import keyring
import logging
import sys
import threading
import time
import pytest
from unittest.mock import patch, MagicMock
import src.cli.app as app_module
from src.cli.app import (
    get_api_key,
    show_key_status,
    handle_command,
    create_agent,
    set_api_key,
    clear_api_key,
    _encrypt_bytes,
    _decrypt_bytes,
    _dpapi_protect,
    _dpapi_unprotect,
    save_api_key_file,
    load_api_key_file,
    TaskSession,
    _KEY_FILE_HEADER,
)


@pytest.fixture(autouse=True)
def _isolate_keyring():
    """测试全程隔离真实 keyring：替换为 fail 后端，结束后恢复，防止污染用户真实凭据"""
    old_keyring = keyring.get_keyring()
    keyring.set_keyring(keyring.backends.fail.Keyring())
    yield
    keyring.set_keyring(old_keyring)


class TestKeyManagement:
    @patch("src.cli.app.keyring.get_password")
    def test_get_api_key_returns_key(self, mock_get, monkeypatch, tmp_path):
        mock_get.return_value = "sk-test123"
        monkeypatch.setattr("src.cli.app._KEY_FILE", tmp_path / "keyfile")
        assert get_api_key() == "sk-test123"

    @patch("src.cli.app.keyring.get_password")
    def test_get_api_key_returns_none_when_not_set(self, mock_get, monkeypatch, tmp_path):
        mock_get.return_value = None
        monkeypatch.setattr("src.cli.app._KEY_FILE", tmp_path / "keyfile")
        assert get_api_key() is None

    def test_real_keyring_not_touched_during_tests(self):
        # fail 后端在测试期生效：任何写入直接抛错，绝不会落到真实 keyring
        with pytest.raises(Exception):
            keyring.set_password("mycodingagent", "api_key", "leak")
        assert isinstance(keyring.get_keyring(), keyring.backends.fail.Keyring)

    def test_show_key_status_configured(self):
        assert "配置" in show_key_status("sk-test")

    def test_show_key_status_not_configured(self):
        assert "未配置" in show_key_status(None)

    def test_show_key_status_does_not_leak_key(self):
        result = show_key_status("sk-1234567890abcdef")
        assert "sk-1234567890abcdef" not in result


class TestCommandHandling:
    def test_handle_help(self):
        result = handle_command("/help", None)
        assert "Commands" in result or "help" in result.lower()

    def test_handle_quit(self):
        result = handle_command("/quit", None)
        assert result == "EXIT"

    def test_handle_exit(self):
        result = handle_command("/exit", None)
        assert result == "EXIT"

    def test_handle_unknown_command(self):
        result = handle_command("/unknown", None)
        assert result is None

    def test_handle_stop_with_extra_suffix_ignored(self):
        # /stopx 等前缀不应误触发 stop
        assert handle_command("/stopx", None) is None
        assert handle_command("/stopsomething", None) is None
        assert handle_command("/stop extra", None) == "已发送中断信号。"

    def test_handle_memory_empty(self):
        mock_agent = MagicMock()
        mock_agent.project_memory.list_keys.return_value = []
        result = handle_command("/memory", mock_agent)
        assert "empty" in result.lower()

    def test_handle_memory_clear(self):
        mock_agent = MagicMock()
        mock_agent.project_memory.list_keys.return_value = []
        result = handle_command("/memory --clear", mock_agent)
        assert "cleared" in result.lower()


class TestConfigHandling:
    @patch("src.cli.app.keyring.get_password")
    @patch("src.cli.app.keyring.set_password")
    def test_set_api_key(self, mock_set, mock_get):
        from src.cli.app import set_api_key
        mock_get.return_value = None
        set_api_key("sk-newkey")
        mock_set.assert_called_once_with("mycodingagent", "api_key", "sk-newkey")

    @patch("src.cli.app.keyring.delete_password")
    def test_clear_api_key(self, mock_delete, monkeypatch, tmp_path):
        monkeypatch.setattr("src.cli.app._KEY_FILE", tmp_path / "keyfile")
        clear_api_key()
        mock_delete.assert_called_once_with("mycodingagent", "api_key")


class TestFileEncryption:
    """平台分叉加密：Windows 用 DPAPI，非 Windows 用 PBKDF2 主密码派生"""

    @staticmethod
    def _linux_env(monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("CODING_AGENT_MASTER_PASSWORD", "test-master-pass")
        monkeypatch.setattr("src.cli.app._PBKDF2_ITERATIONS", 1000)
        monkeypatch.setattr("src.cli.app._KEY_FILE", tmp_path / "keyfile")

    def test_pbkdf2_encrypt_decrypt_roundtrip(self, monkeypatch, tmp_path):
        self._linux_env(monkeypatch, tmp_path)
        data = b"sk-1234567890abcdef1234567890abcdef"
        encrypted = _encrypt_bytes(data)
        assert encrypted != data
        assert _decrypt_bytes(encrypted) == data

    def test_pbkdf2_random_salt_differs(self, monkeypatch, tmp_path):
        self._linux_env(monkeypatch, tmp_path)
        first = _encrypt_bytes(b"sk-secret-1234567890")
        second = _encrypt_bytes(b"sk-secret-1234567890")
        assert first != second

    def test_windows_path_uses_dpapi(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "win32")
        calls = []

        def fake_protect(data: bytes) -> bytes:
            calls.append("protect")
            return b"enc:" + data

        def fake_unprotect(payload: bytes) -> bytes:
            calls.append("unprotect")
            return payload[len("enc:"):]

        monkeypatch.setattr("src.cli.app._dpapi_protect", fake_protect)
        monkeypatch.setattr("src.cli.app._dpapi_unprotect", fake_unprotect)
        assert _decrypt_bytes(_encrypt_bytes(b"sk-key")) == b"sk-key"
        assert calls == ["protect", "unprotect"]

    @pytest.mark.skipif(sys.platform != "win32", reason="真实 DPAPI 仅 Windows 可用")
    def test_dpapi_real_roundtrip_on_windows(self):
        data = "sk-中文密钥-test-1234567890".encode("utf-8")
        encrypted = _dpapi_protect(data)
        assert encrypted != data
        assert _dpapi_unprotect(encrypted) == data


class TestMasterPassword:
    """主密码获取：headless 环境（无 TTY）下 getpass 抛 EOFError 应转为明确 ValueError"""

    def test_eof_error_becomes_value_error_with_hint(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.delenv("CODING_AGENT_MASTER_PASSWORD", raising=False)
        monkeypatch.setattr("src.cli.app._MASTER_PASSWORD", None)

        def raise_eof(prompt=""):
            raise EOFError()

        monkeypatch.setattr("getpass.getpass", raise_eof)
        with pytest.raises(ValueError, match="CODING_AGENT_MASTER_PASSWORD"):
            app_module._get_master_password()

    def test_env_password_wins_over_eof(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("CODING_AGENT_MASTER_PASSWORD", "env-pass")
        monkeypatch.setattr("src.cli.app._MASTER_PASSWORD", None)

        def raise_eof(prompt=""):
            raise EOFError()

        monkeypatch.setattr("getpass.getpass", raise_eof)
        assert app_module._get_master_password() == "env-pass"


class TestApiKeyFile:
    """密钥文件存取：加密后落盘、损坏提示、缺失返回 None"""

    @staticmethod
    def _linux_env(monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("CODING_AGENT_MASTER_PASSWORD", "test-master-pass")
        monkeypatch.setattr("src.cli.app._PBKDF2_ITERATIONS", 1000)
        monkeypatch.setattr("src.cli.app._KEY_FILE", tmp_path / "keyfile")

    def test_save_and_load_roundtrip(self, monkeypatch, tmp_path):
        self._linux_env(monkeypatch, tmp_path)
        save_api_key_file("sk-secret-123")
        assert app_module._KEY_FILE.exists()
        assert load_api_key_file() == "sk-secret-123"

    def test_load_missing_file_returns_none(self, monkeypatch, tmp_path):
        self._linux_env(monkeypatch, tmp_path)
        assert load_api_key_file() is None

    def test_load_corrupt_file_returns_none_and_warns(self, monkeypatch, tmp_path, caplog):
        self._linux_env(monkeypatch, tmp_path)
        app_module._KEY_FILE.write_text(_KEY_FILE_HEADER + base64.b64encode(b"\xff\xfe\xfd").decode("ascii"), encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="src.cli.app"):
            assert load_api_key_file() is None
        assert any("解密失败" in record.message for record in caplog.records)

    def test_load_unknown_format_returns_none_and_warns(self, monkeypatch, tmp_path, caplog):
        self._linux_env(monkeypatch, tmp_path)
        app_module._KEY_FILE.write_text("legacy-garbage", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="src.cli.app"):
            assert load_api_key_file() is None
        assert any("格式" in record.message for record in caplog.records)


class TestKeyManagementExtended:
    """keyring 失败时的日志与文件回退、保存失败显式报错"""

    @staticmethod
    def _linux_env(monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("CODING_AGENT_MASTER_PASSWORD", "test-master-pass")
        monkeypatch.setattr("src.cli.app._PBKDF2_ITERATIONS", 1000)
        monkeypatch.setattr("src.cli.app._KEY_FILE", tmp_path / "keyfile")

    def test_get_api_key_falls_back_to_file_with_warning(self, monkeypatch, tmp_path, caplog):
        self._linux_env(monkeypatch, tmp_path)
        save_api_key_file("sk-file-key")
        monkeypatch.setattr("src.cli.app.keyring.get_password", MagicMock(side_effect=RuntimeError("keyring down")))
        with caplog.at_level(logging.WARNING, logger="src.cli.app"):
            key = get_api_key()
        assert key == "sk-file-key"
        assert any("keyring" in record.message for record in caplog.records)

    def test_set_api_key_both_backends_fail_raises(self, monkeypatch, tmp_path):
        self._linux_env(monkeypatch, tmp_path)
        monkeypatch.setattr("src.cli.app.keyring.set_password", MagicMock(side_effect=RuntimeError("keyring down")))
        monkeypatch.setattr("src.cli.app.save_api_key_file", MagicMock(side_effect=OSError("disk full")))
        with pytest.raises(RuntimeError, match="保存失败"):
            set_api_key("sk-new")

    def test_clear_api_key_tolerates_keyring_failure(self, monkeypatch, tmp_path, caplog):
        self._linux_env(monkeypatch, tmp_path)
        save_api_key_file("sk-old")
        monkeypatch.setattr("src.cli.app.keyring.delete_password", MagicMock(side_effect=RuntimeError("keyring down")))
        with caplog.at_level(logging.WARNING, logger="src.cli.app"):
            clear_api_key()
        assert not app_module._KEY_FILE.exists()
        assert any("keyring" in record.message for record in caplog.records)


class TestTaskSession:
    """后台线程运行 + /stop 中断语义"""

    @staticmethod
    def _blocking_agent():
        agent = MagicMock()

        def run(user_input, on_progress=None, on_confirm=None):
            for _ in range(2000):
                if agent.stop.called:
                    return "已中断"
                time.sleep(0.002)
            return "completed"

        agent.run.side_effect = run
        return agent

    def test_stop_interrupts_running_task(self):
        agent = self._blocking_agent()
        session = TaskSession(agent)
        session.start("task")
        time.sleep(0.05)
        assert session.running
        session.stop()
        assert not session.running
        assert agent.stop.called

    def test_run_exception_is_caught_and_reported(self, capsys):
        agent = MagicMock()
        agent.run.side_effect = RuntimeError("boom-error")
        session = TaskSession(agent)
        session.start("task")
        session.join(timeout=5)
        out = capsys.readouterr().out
        assert "boom-error" in out
        assert not session.running

    def test_start_second_task_while_running_rejected(self):
        agent = self._blocking_agent()
        session = TaskSession(agent)
        session.start("first")
        time.sleep(0.03)
        with pytest.raises(RuntimeError):
            session.start("second")
        session.stop()

    def test_confirm_flow_via_main_thread(self):
        agent = MagicMock()

        def run(user_input, on_progress=None, on_confirm=None):
            approved = on_confirm("确认执行 rm -rf /?")
            return "approved" if approved else "denied"

        agent.run.side_effect = run
        session = TaskSession(agent)
        session.start("task")
        deadline = time.time() + 5
        while not session.has_pending_confirm() and time.time() < deadline:
            time.sleep(0.01)
        assert session.has_pending_confirm()
        message, holder = session.pending_confirm
        assert "rm -rf" in message
        session.answer_confirm(True)
        session.join(timeout=5)
        assert not session.running
