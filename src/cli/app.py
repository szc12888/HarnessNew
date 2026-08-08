import base64
import ctypes
import hashlib
import json
import keyring
import logging
import os
import sys
import threading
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

logger = logging.getLogger(__name__)

KEYRING_SERVICE = "mycodingagent"
KEYRING_USERNAME = "api_key"
_KEY_FILE = Path.home() / ".coding_agent_key"
_KEY_FILE_HEADER = "encv1:"

_CRYPTPROTECT_UI_FORBIDDEN = 0x1
_PBKDF2_ITERATIONS = 200_000
_PBKDF2_SALT_LEN = 16
_MASTER_PASSWORD: str | None = None


class _DataBlob(ctypes.Structure):
    """DATA_BLOB：DPAPI 输入输出的字节容器"""

    _fields_ = [
        ("cbData", ctypes.c_ulong),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_protect(data: bytes) -> bytes:
    """用 Windows DPAPI 加密字节，密钥由当前用户登录凭据保护，无 UI 弹窗"""
    blob_in = _DataBlob(
        len(data),
        ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = _DataBlob()
    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None,
        _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out),
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(payload: bytes) -> bytes:
    """用 Windows DPAPI 解密字节（当前用户登录凭据）"""
    blob_in = _DataBlob(
        len(payload),
        ctypes.cast(ctypes.create_string_buffer(payload, len(payload)), ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = _DataBlob()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None,
        _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out),
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _get_master_password() -> str:
    """获取非 Windows 主密码：环境变量优先，其次本次会话缓存，最后交互输入"""
    global _MASTER_PASSWORD
    env_pw = os.environ.get("CODING_AGENT_MASTER_PASSWORD")
    if env_pw:
        return env_pw
    if _MASTER_PASSWORD is None:
        import getpass
        try:
            _MASTER_PASSWORD = getpass.getpass("请输入主密码（用于加密存储 API key，本次会话内记住）: ")
        except EOFError:
            # headless 环境（Docker/CI 无 TTY）下无法交互输入，提示用户走环境变量
            raise ValueError("无法交互输入主密码，请设置 CODING_AGENT_MASTER_PASSWORD 环境变量") from None
        if not _MASTER_PASSWORD:
            raise ValueError("主密码不能为空，请通过 CODING_AGENT_MASTER_PASSWORD 环境变量提供")
    return _MASTER_PASSWORD


def _pbkdf2_keystream(master_key: bytes, length: int) -> bytes:
    """由 PBKDF2 派生主密钥再派生与明文等长的伪随机流，用于 XOR 流加密"""
    return hashlib.pbkdf2_hmac("sha256", master_key, b"coding-agent-keystream", 1, dklen=length)


def _pbkdf2_encrypt(data: bytes) -> bytes:
    """PBKDF2 派生密钥 + XOR 流加密，salt 随机 16 字节拼在密文头部"""
    password = _get_master_password()
    salt = os.urandom(_PBKDF2_SALT_LEN)
    master_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    stream = _pbkdf2_keystream(master_key, len(data))
    return salt + bytes(b ^ s for b, s in zip(data, stream))


def _pbkdf2_decrypt(payload: bytes) -> bytes:
    """PBKDF2 XOR 流解密，密钥由密文头部 salt 重派生"""
    password = _get_master_password()
    salt, ciphertext = payload[:_PBKDF2_SALT_LEN], payload[_PBKDF2_SALT_LEN:]
    master_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    stream = _pbkdf2_keystream(master_key, len(ciphertext))
    return bytes(b ^ s for b, s in zip(ciphertext, stream))


def _encrypt_bytes(data: bytes) -> bytes:
    """平台分叉加密：Windows 走 DPAPI，其余平台走 PBKDF2 主密码派生"""
    if sys.platform == "win32":
        return _dpapi_protect(data)
    return _pbkdf2_encrypt(data)


def _decrypt_bytes(payload: bytes) -> bytes:
    """平台分叉解密"""
    if sys.platform == "win32":
        return _dpapi_unprotect(payload)
    return _pbkdf2_decrypt(payload)


def save_api_key_file(key: str) -> None:
    """加密写入密钥文件（Windows DPAPI / 其他平台主密码 PBKDF2），权限 0600"""
    payload = _KEY_FILE_HEADER + base64.b64encode(_encrypt_bytes(key.encode("utf-8"))).decode("ascii")
    _KEY_FILE.write_text(payload, encoding="utf-8")
    # chmod 仅 POSIX 生效；Windows 上 NTFS 无 POSIX 权限位，文件内容靠 DPAPI 加密保护
    _KEY_FILE.chmod(0o600)


def load_api_key_file() -> str | None:
    """读取并解密密钥文件；缺失返回 None，损坏/解密失败记 warning 并返回 None"""
    if not _KEY_FILE.exists():
        return None
    raw = _KEY_FILE.read_text(encoding="utf-8").strip()
    if not raw.startswith(_KEY_FILE_HEADER):
        logger.warning("API key 文件格式无法识别，请用 /config --setkey 重新设置")
        return None
    try:
        return _decrypt_bytes(base64.b64decode(raw[len(_KEY_FILE_HEADER):])).decode("utf-8")
    except Exception as exc:
        logger.warning("API key 文件解密失败，请用 /config --setkey 重新设置: %s", exc)
        return None


def get_api_key() -> str | None:
    try:
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
        if key:
            return key
    except Exception as exc:
        logger.warning("keyring 读取失败，回退文件存储: %s", exc)
    if _KEY_FILE.exists():
        try:
            return load_api_key_file()
        except Exception as exc:
            logger.warning("密钥文件读取失败: %s", exc)
    return None


def set_api_key(key: str) -> None:
    """保存 API key：keyring 优先，失败回退加密文件；全部失败时显式抛错"""
    saved = False
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, key)
        saved = True
    except Exception as exc:
        logger.warning("keyring 保存失败，回退文件存储: %s", exc)
    if not saved:
        try:
            save_api_key_file(key)
            saved = True
        except Exception as exc:
            logger.warning("密钥文件保存失败: %s", exc)
    if not saved:
        raise RuntimeError("API key 保存失败：keyring 与文件存储均不可用")


def clear_api_key() -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except Exception as exc:
        logger.warning("keyring 清除失败: %s", exc)
    try:
        if _KEY_FILE.exists():
            _KEY_FILE.unlink()
    except Exception as exc:
        logger.warning("密钥文件删除失败: %s", exc)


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
            "  /stop              - 中断当前任务\n"
            "  /quit, /exit       - Exit"
        )

    if cmd == "/stop":
        if agent:
            agent.stop()
        return "已发送中断信号。"

    if cmd == "/memory":
        if len(parts) > 1 and parts[1] == "--clear":
            if agent and hasattr(agent, 'project_memory'):
                pm = agent.project_memory
                for key in pm.list_keys():
                    pm.delete(key)
            return "Project memory cleared."
        if agent and hasattr(agent, 'project_memory'):
            pm = agent.project_memory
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


class TaskSession:
    """后台线程执行 agent 任务，主线程持续读命令，/stop 可实时中断"""

    def __init__(self, agent):
        self._agent = agent
        self._thread = None
        self._confirm_message = None
        self._confirm_holder = None
        self._confirm_event = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, user_input: str) -> None:
        """后台启动任务；已有任务在运行时拒绝"""
        if self.running:
            raise RuntimeError("已有任务正在运行")
        self._thread = threading.Thread(
            target=self._run, args=(user_input,), daemon=True, name="agent-task"
        )
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        """请求中断并等待线程退出（最多 timeout 秒，超时后线程后台结束）"""
        if not self.running:
            return
        self._agent.stop()
        self._resolve_pending_confirm(False)
        self._thread.join(timeout)

    def join(self, timeout: float | None = None) -> None:
        """等待任务线程退出"""
        if self._thread is not None:
            self._thread.join(timeout)

    def has_pending_confirm(self) -> bool:
        """是否有等待主线程回答的护栏确认"""
        return self._confirm_holder is not None

    @property
    def pending_confirm(self):
        """返回 (提示信息, 结果槽)，主线程回答后调用 answer_confirm"""
        return (self._confirm_message, self._confirm_holder)

    def answer_confirm(self, approved: bool) -> None:
        """主线程回答护栏确认，唤醒后台线程"""
        self._resolve_pending_confirm(approved)

    def _resolve_pending_confirm(self, approved: bool) -> None:
        if self._confirm_holder is None:
            return
        self._confirm_holder[0] = approved
        self._confirm_event.set()
        self._confirm_message = None
        self._confirm_holder = None
        self._confirm_event = None

    def _run(self, user_input: str) -> None:
        try:
            result = self._agent.run(user_input, on_progress=print, on_confirm=self._confirm)
            print(f"\n{result}")
        except Exception as exc:
            print(f"\n任务执行出错: {exc}")

    def _confirm(self, message: str) -> bool:
        """后台线程挂起等待主线程回答确认"""
        holder: list = [None]
        event = threading.Event()
        self._confirm_message = message
        self._confirm_holder = holder
        self._confirm_event = event
        event.wait()
        return bool(holder[0])


def main():
    config = load_config()
    stored_key = get_api_key()
    api_key = stored_key or os.environ.get("MY_AGENT_API_KEY")

    if not api_key:
        print("No API key configured. Use /config --setkey to set your API key.")
        print("Or set the MY_AGENT_API_KEY environment variable.")
    elif stored_key is None and _KEY_FILE.exists():
        print("API key 文件读取/解密失败，请用 /config --setkey 重新设置。")

    agent = create_agent(config, api_key or "placeholder")
    session = TaskSession(agent)

    print("Coding Agent Harness v0.1.0")
    print("Type /help for commands, /quit to exit.")

    while True:
        if session.has_pending_confirm():
            message, _ = session.pending_confirm
            print(f"\n{message}")
            ans = input("确认执行？(y/n): ").strip().lower()
            if ans in ("y", "yes"):
                session.answer_confirm(True)
            elif ans in ("n", "no"):
                session.answer_confirm(False)
            else:
                print("请输入 y 或 n")
            continue

        try:
            user_input = input("\n> ").strip()
        except (KeyboardInterrupt, EOFError):
            session.stop()
            print("\nGoodbye.")
            break

        if not user_input:
            continue

        cmd_result = handle_command(user_input, agent)
        if cmd_result == "EXIT":
            session.stop()
            print("Goodbye.")
            break
        if cmd_result is not None:
            print(cmd_result)
            lowered = user_input.strip().lower()
            # 精确匹配 /stop（含 /stop 后带参数的场景），避免 /stopx 前缀误触发
            if lowered == "/stop" or lowered.startswith("/stop "):
                session.stop()
            continue

        if user_input.startswith("/config"):
            parts = user_input.strip().split()
            if len(parts) > 1 and parts[1] == "--setkey":
                if session.running:
                    print("任务正在运行中，请先输入 /stop 中断。")
                    continue
                import getpass
                new_key = getpass.getpass("Enter API key: ")
                try:
                    set_api_key(new_key)
                except RuntimeError as exc:
                    print(f"\n{exc}")
                    continue
                api_key = new_key
                agent = create_agent(config, api_key)
                session = TaskSession(agent)
                print("API key set.")
            elif len(parts) > 1 and parts[1] == "--clearkey":
                if session.running:
                    print("任务正在运行中，请先输入 /stop 中断。")
                    continue
                clear_api_key()
                api_key = None
                print("API key cleared.")
            else:
                print(show_key_status(api_key))
            continue

        if not api_key:
            print("No API key configured. Use /config --setkey to set your API key.")
            continue

        if session.running:
            print("任务正在运行中，输入 /stop 中断")
            continue

        print("思考中...")
        session.start(user_input)


if __name__ == "__main__":
    main()