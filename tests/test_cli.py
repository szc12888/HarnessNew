import keyring
import pytest
from unittest.mock import patch, MagicMock
from src.cli.app import (
    get_api_key,
    show_key_status,
    handle_command,
    create_agent,
)


class TestKeyManagement:
    def setup_method(self):
        try:
            keyring.set_password("mycodingagent", "api_key", "")
        except keyring.errors.PasswordSetError:
            pass

    @patch("src.cli.app.keyring.get_password")
    def test_get_api_key_returns_key(self, mock_get):
        mock_get.return_value = "sk-test123"
        assert get_api_key() == "sk-test123"

    @patch("src.cli.app.keyring.get_password")
    def test_get_api_key_returns_none_when_not_set(self, mock_get):
        mock_get.return_value = None
        assert get_api_key() is None

    def test_show_key_status_configured(self):
        assert "configured" in show_key_status("sk-test").lower()

    def test_show_key_status_not_configured(self):
        assert "not configured" in show_key_status(None).lower()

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

    def test_handle_memory_empty(self):
        mock_agent = MagicMock()
        mock_agent._context_builder._project.list_keys.return_value = []
        result = handle_command("/memory", mock_agent)
        assert "empty" in result.lower()

    def test_handle_memory_clear(self):
        mock_agent = MagicMock()
        mock_agent._context_builder._project.list_keys.return_value = []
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
    def test_clear_api_key(self, mock_delete):
        from src.cli.app import clear_api_key
        clear_api_key()
        mock_delete.assert_called_once_with("mycodingagent", "api_key")