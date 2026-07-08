from src.core.types import Message, StructuredFeedback
from src.memory.store import MemoryStore


SYSTEM_PROMPT = """You are a coding assistant that helps developers write, edit, and test code.

You have access to the following tools:
- read_file: Read a file with optional line range (start_line, end_line)
- write_file: Create or overwrite a file, or replace lines by range
- shell: Execute a shell command
- run_test: Run tests and capture output

Rules:
- Always read a file before editing it.
- Use absolute or relative paths when writing files.
- When tests fail, analyze the error and fix the code.
- Do not execute dangerous commands (rm -rf, DROP TABLE, git push --force).
- Respond with a text message when done, not a tool call.
"""


class ContextBuilder:
    def __init__(self, session_memory: MemoryStore, project_memory: MemoryStore):
        self._session = session_memory
        self._project = project_memory

    def build(self, user_input: str, feedback: StructuredFeedback | None = None) -> list[Message]:
        messages = []

        project_context = self._build_project_context()
        system_content = SYSTEM_PROMPT
        if project_context:
            system_content += f"\n\nProject context:\n{project_context}"
        messages.append(Message(role="system", content=system_content))

        history = self._session.load("history") or []
        for entry in history:
            messages.append(Message(role=entry["role"], content=entry["content"]))

        if feedback:
            feedback_text = (
                f"Feedback from previous action:\n"
                f"Status: {feedback.status}\n"
                f"Type: {feedback.type}\n"
                f"Summary: {feedback.summary}\n"
                f"Details: {feedback.details}\n"
                f"Suggestion: {feedback.suggestion}"
            )
            messages.append(Message(role="user", content=feedback_text))

        messages.append(Message(role="user", content=user_input))
        return messages

    def _build_project_context(self) -> str:
        keys = self._project.list_keys()
        if not keys:
            return ""
        parts = []
        for key in keys:
            value = self._project.load(key)
            parts.append(f"- {key}: {value}")
        return "\n".join(parts)