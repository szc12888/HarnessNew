from src.core.types import Message
from src.memory.session_memory import SessionMemory
from src.memory.project_memory import ProjectMemory
from src.context.builder import ContextBuilder
import tempfile
import os


class TestContextBuilder:
    def setup_method(self):
        self.session = SessionMemory()
        self.tmpdir = tempfile.mkdtemp()
        self.project = ProjectMemory(os.path.join(self.tmpdir, "memory.json"))
        self.builder = ContextBuilder(self.session, self.project)

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_build_basic_message(self):
        messages = self.builder.build("hello")
        assert len(messages) >= 2
        assert messages[0].role == "system"
        assert messages[-1].role == "user"
        assert messages[-1].content == "hello"

    def test_build_includes_project_memory(self):
        self.project.save("convention", "use snake_case")
        builder = ContextBuilder(self.session, self.project)
        messages = builder.build("write code")
        system_msg = messages[0].content
        assert "snake_case" in system_msg

    def test_build_includes_session_history(self):
        self.session.save("history", [
            {"role": "user", "content": "write a function"},
            {"role": "assistant", "content": "ok"},
        ])
        messages = self.builder.build("add tests")
        assert len(messages) >= 4
        roles = [m.role for m in messages]
        assert "user" in roles[1:3]
        assert "assistant" in roles[1:3]

    def test_build_skips_malformed_history_entries(self):
        # 缺 role / 缺 content / 非 dict 的畸形条目不应让构建崩溃，应被跳过
        self.session.save("history", [
            {"role": "user", "content": "write a function"},
            {"role": "assistant"},
            {"content": "orphan content"},
            42,
            {},
            {"role": "assistant", "content": "ok"},
        ])
        messages = self.builder.build("add tests")
        contents = [m.content for m in messages]
        assert "write a function" in contents
        assert "ok" in contents
        assert messages[-1].content == "add tests"
        assert "orphan content" not in contents

    def test_build_dedups_repeated_user_input(self):
        # 去重仅在显式开启时生效（runner 首轮 build 传 skip_if_last_duplicate=True）：
        # history 末尾已是与 user_input 相同的 user 消息时不再追加，避免同一内容双写
        self.session.save("history", [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"},
            {"role": "user", "content": "hello"},
        ])
        messages = self.builder.build("hello", skip_if_last_duplicate=True)
        assert len(messages) == 4
        assert messages[-1].role == "user"
        assert messages[-1].content == "hello"

    def test_build_appends_same_input_when_flag_off(self):
        # 跨轮相同输入（默认 flag=False）应照常追加：历史 2 份副本 + 追加 1 份，
        # 修复前去重无条件吞掉追加，只剩历史里的 2 份
        self.session.save("history", [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"},
            {"role": "user", "content": "hello"},
        ])
        messages = self.builder.build("hello")
        user_hello = [m for m in messages if m.role == "user" and m.content == "hello"]
        assert len(user_hello) == 3
        assert messages[-1].role == "user"
        assert messages[-1].content == "hello"