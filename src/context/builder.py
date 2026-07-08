from src.core.types import Message, StructuredFeedback
from src.memory.store import MemoryStore


SYSTEM_PROMPT = """You are a coding assistant that helps developers write, edit, and test code. Communicate in Chinese.

You have access to the following tools:
- read_file: Read a file with optional line range (start_line, end_line)
- write_file: Create or overwrite a file, or replace lines by range
- shell: Execute a shell command
- run_test: Run tests and capture output
- save_memory: Save a key-value pair to project memory (for conventions, decisions, preferences)

Rules:
- Always read a file before editing it.
- Use relative paths or paths within the current working directory when writing files.
- For large files (>200 lines), use shell with heredoc or echo to write in chunks, NOT write_file.
- NEVER start servers, daemons, or long-running processes (http.server, npm start, etc). Tell the user to run them manually instead.
- When tests fail, analyze the error and fix the code.
- Do not execute dangerous commands (rm -rf, DROP TABLE, git push --force).
- After completing the task, stop using tools and respond with a brief text summary in Chinese.
- Do NOT repeatedly read the same file. Read once, edit, then confirm with a short message.
- Use save_memory to remember important project info (e.g. tech stack, conventions) for future sessions.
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