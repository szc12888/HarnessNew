from src.core.types import ToolCall, Message, RetryAction, GuardResult
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.guardrail.guardrail import Guardrail
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.store import MemoryStore


class AgentRunner:
    def __init__(
        self,
        provider: LLMProvider,
        dispatcher: ToolDispatcher,
        guardrail: Guardrail,
        feedback_loop: FeedbackLoop,
        context_builder: ContextBuilder,
        session_memory: MemoryStore,
        max_iterations: int = 20,
    ):
        self._provider = provider
        self._dispatcher = dispatcher
        self._guardrail = guardrail
        self._feedback_loop = feedback_loop
        self._context_builder = context_builder
        self._session = session_memory
        self._parser = ActionParser()
        self._max_iterations = max_iterations

    def run(self, user_input: str) -> str:
        retry_count = 0
        iteration = 0

        while iteration < self._max_iterations:
            iteration += 1

            context = self._context_builder.build(user_input)
            response = self._provider.chat(context, self._build_tool_schemas())
            action = self._parser.parse(response)

            if isinstance(action, Message):
                self._store_history(user_input, action.content)
                return action.content

            guard_result = self._guardrail.check(action)
            if guard_result == GuardResult.BLOCK:
                self._store_history(user_input, f"[BLOCKED] {action.name}")
                return f"Action blocked by guardrail: {action.name}"

            if guard_result == GuardResult.NEED_CONFIRM:
                self._store_history(user_input, f"[NEED_CONFIRM] {action.name}")
                return f"Action requires confirmation: {action.name}"

            result = self._dispatcher.dispatch(action)
            self._store_history(user_input, f"[TOOL:{action.name}] {result.data or result.error}")

            decision = self._feedback_loop.process(result, action.name, retry_count)

            if decision.action == RetryAction.CONTINUE:
                retry_count = 0
                continue
            elif decision.action in (RetryAction.RETRY, RetryAction.AUTO_FIX):
                retry_count += 1
                feedback = self._feedback_loop.build_feedback(result, action.name)
                user_input = self._build_retry_prompt(feedback)
                continue
            elif decision.action == RetryAction.HITL:
                return f"Need human input: {decision.reason}"
            elif decision.action == RetryAction.STOP:
                return f"Stopped: {decision.reason}"

        return "Stopped: max iterations reached"

    def _store_history(self, user_input: str, assistant_response: str):
        history = self._session.load("history") or []
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": assistant_response})
        self._session.save("history", history)

    def _build_tool_schemas(self) -> list[ToolSchema]:
        schemas = []
        for tool in self._dispatcher.list_tools():
            schemas.append(ToolSchema(
                function_name=tool.name,
                description=tool.description,
                parameters=tool.parameters,
            ))
        return schemas

    def _build_retry_prompt(self, feedback) -> str:
        return (
            f"Feedback from previous action:\n"
            f"Status: {feedback.status}\n"
            f"Type: {feedback.type}\n"
            f"Summary: {feedback.summary}\n"
            f"Details: {feedback.details}\n"
            f"Suggestion: {feedback.suggestion}\n\n"
            f"Please fix the issue and try again."
        )