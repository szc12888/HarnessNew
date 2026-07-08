import keyring
import sys
import os
import json
import base64
import hashlib
from pathlib import Path
from src.core.config import load_config
from src.core.types import Message
from src.llm.deepseek_provider import DeepSeekProvider
from src.llm.openai_provider import OpenAIProvider
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.tools.read_file import ReadFileTool
from src.tools.write_file import WriteFileTool
from src.tools.shell import ShellTool
from src.tools.run_test import RunTestTool
from src.tools.save_memory import SaveMemoryTool
from src.guardrail.guardrail import Guardrail
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.agent_runner import AgentRunner

KEYRING_SERVICE = "mycodingagent"
KEYRING_USERNAME = "api_key"
_KEY_FILE = Path.home() / ".coding_agent_key"


def _machine_key() -> bytes:
    """基于机器名生成固定密钥（非完美安全，但比明文好）"""
    import socket
    machine = socket.gethostname()
    return hashlib.sha256(machine.encode()).digest()


def _xor_encrypt(data: str) -> str:
    key = _machine_key()
    raw = data.encode("utf-8")
    enc = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
    return base64.b64encode(enc).decode("ascii")


def _xor_decrypt(data: str) -> str:
    key = _machine_key()
    enc = base64.b64decode(data)
    dec = bytes(b ^ key[i % len(key)] for i, b in enumerate(enc))
    return dec.decode("utf-8")


def get_api_key() -> str | None:
    try:
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
        if key:
            return key
    except Exception:
        pass
    if _KEY_FILE.exists():
        try:
            return _xor_decrypt(_KEY_FILE.read_text(encoding="utf-8").strip())
        except Exception:
            pass
    return None


def set_api_key(key: str) -> None:
    saved = False
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, key)
        saved = True
    except Exception:
        pass
    if not saved:
        try:
            _KEY_FILE.write_text(_xor_encrypt(key), encoding="utf-8")
            _KEY_FILE.chmod(0o600)
        except Exception:
            pass


def clear_api_key() -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except Exception:
        pass
    try:
        if _KEY_FILE.exists():
            _KEY_FILE.unlink()
    except Exception:
        pass


def show_key_status(key: str | None) -> str:
    if key:
        return "API key 已配置"
    return "API key 未配置"


def handle_command(text: str, agent) -> str | None:
    parts = text.strip().split()
    cmd = parts[0].lower()

    if cmd in ("/quit", "/exit"):
        return "EXIT"

    if cmd == "/help":
        return (
            "Commands:\n"
            "  /help              - Show this help\n"
            "  /config            - Show API key status\n"
            "  /config --setkey   - Set API key\n"
            "  /config --clearkey - Clear API key\n"
            "  /memory            - Show project memory\n"
            "  /memory --clear    - Clear project memory\n"
            "  /stop              - Clear session history\n"
            "  /quit, /exit       - Exit"
        )

    if cmd == "/stop":
        if agent:
            agent.stop()
        return "已发送中断信号。"

    if cmd == "/memory":
        if len(parts) > 1 and parts[1] == "--clear":
            if agent and hasattr(agent, '_context_builder'):
                pm = agent._context_builder._project
                for key in pm.list_keys():
                    pm.delete(key)
            return "Project memory cleared."
        if agent and hasattr(agent, '_context_builder'):
            pm = agent._context_builder._project
            keys = pm.list_keys()
            if not keys:
                return "Project memory is empty."
            return "Project memory:\n" + "\n".join(f"  {k}: {pm.load(k)}" for k in keys)
        return "Agent not initialized."

    return None


def create_agent(config, api_key):
    session_memory = SessionMemory()
    project_memory = ProjectMemory()

    if config.llm.provider == "deepseek":
        llm = DeepSeekProvider(
            api_key=api_key,
            model=config.llm.model,
            base_url=config.llm.base_url,
            max_tokens=config.llm.max_tokens,
        )
    else:
        llm = OpenAIProvider(
            api_key=api_key,
            model=config.llm.model,
            base_url=config.llm.base_url,
            max_tokens=config.llm.max_tokens,
        )

    dispatcher = ToolDispatcher()
    dispatcher.register(ReadFileTool())
    dispatcher.register(WriteFileTool())
    dispatcher.register(ShellTool(timeout=config.shell.timeout))
    dispatcher.register(RunTestTool())
    dispatcher.register(SaveMemoryTool(project_memory))

    guardrail = Guardrail(
        workspace=os.path.abspath(config.workspace),
        blacklist=config.guardrail.blacklist,
        confirm_list=config.guardrail.confirm_list,
    )

    feedback_loop = FeedbackLoop(max_retries=config.retry.max_retries)

    context_builder = ContextBuilder(session_memory, project_memory)

    return AgentRunner(
        provider=llm,
        dispatcher=dispatcher,
        guardrail=guardrail,
        feedback_loop=feedback_loop,
        context_builder=context_builder,
        session_memory=session_memory,
        max_iterations=config.retry.max_iterations,
    )


def main():
    config = load_config()
    api_key = get_api_key() or os.environ.get("MY_AGENT_API_KEY")

    if not api_key:
        print("No API key configured. Use /config --setkey to set your API key.")
        print("Or set the MY_AGENT_API_KEY environment variable.")

    agent = create_agent(config, api_key or "placeholder")

    print("Coding Agent Harness v0.1.0")
    print("Type /help for commands, /quit to exit.")

    while True:
        try:
            user_input = input("\n> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye.")
            break

        if not user_input:
            continue

        cmd_result = handle_command(user_input, agent)
        if cmd_result == "EXIT":
            print("Goodbye.")
            break
        if cmd_result is not None:
            print(cmd_result)
            continue

        if user_input.startswith("/config"):
            parts = user_input.strip().split()
            if len(parts) > 1 and parts[1] == "--setkey":
                import getpass
                new_key = getpass.getpass("Enter API key: ")
                set_api_key(new_key)
                api_key = new_key
                agent = create_agent(config, api_key)
                print("API key set.")
            elif len(parts) > 1 and parts[1] == "--clearkey":
                clear_api_key()
                api_key = None
                print("API key cleared.")
            else:
                print(show_key_status(api_key))
            continue

        if not api_key:
            print("No API key configured. Use /config --setkey to set your API key.")
            continue

        print("思考中...")

        def on_confirm(message):
            print(f"\n⚠️ {message}")
            while True:
                ans = input("确认执行？(y/n): ").strip().lower()
                if ans in ("y", "yes"):
                    return True
                if ans in ("n", "no"):
                    return False

        result = agent.run(user_input, on_progress=print, on_confirm=on_confirm)
        print(f"\n{result}")


if __name__ == "__main__":
    main()