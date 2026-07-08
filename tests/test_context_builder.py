from src.core.types import Message, StructuredFeedback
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

    def test_build_with_feedback(self):
        fb = StructuredFeedback(
            status="error", type="test_failure",
            summary="test failed", details="1 != 2",
            suggestion="check logic",
        )
        messages = self.builder.build("fix it", feedback=fb)
        user_msgs = [m for m in messages if m.role == "user"]
        assert len(user_msgs) >= 1
        assert "Feedback" in user_msgs[0].content
        assert "test_failure" in user_msgs[0].content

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