from src.core.types import Message, RetryAction, GuardResult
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
        self._stop = False

    @property
    def project_memory(self):
        return self._context_builder._project

    def stop(self):
        self._stop = True

    def run(self, user_input: str, on_progress=None, on_confirm=None) -> str:
        self._stop = False
        retry_count = 0
        iteration = 0
        self._store_history(user_input, "")

        try:
            while not self._stop and iteration < self._max_iterations:
                iteration += 1

                context = self._context_builder.build(user_input)
                response = self._provider.chat(context, self._build_tool_schemas())
                action = self._parser.parse(response)

                if isinstance(action, Message):
                    if action.content:
                        self._store_assistant(action.content)
                        return action.content
                    return "Done."

                if not action.name:
                    user_input = "工具调用缺少函数名，请重新调用。"
                    self._store_history(user_input, "")
                    retry_count += 1
                    if retry_count >= 3:
                        return "已停止: 工具调用连续3次无效"
                    continue

                if on_progress:
                    on_progress(f"[Tool] {action.name}({action.args})")

                guard_result = self._guardrail.check(action)

                if guard_result == GuardResult.BLOCK:
                    msg = f"护栏拦截: {action.name}({action.args})。确认执行？"
                    if on_confirm:
                        approved = on_confirm(msg)
                        if not approved:
                            self._store_assistant(f"[用户拒绝] {action.name}")
                            return f"用户取消了操作: {action.name}"
                    else:
                        self._store_assistant(f"[BLOCKED] {action.name}")
                        return f"动作被护栏拦截: {action.name}"

                elif guard_result == GuardResult.NEED_CONFIRM:
                    msg = f"需要确认: {action.name}({action.args})。确认执行？"
                    if on_confirm:
                        approved = on_confirm(msg)
                        if not approved:
                            self._store_assistant(f"[用户拒绝] {action.name}")
                            return f"用户取消了操作: {action.name}"
                    else:
                        self._store_assistant(f"[NEED_CONFIRM] {action.name}")
                        return f"需要确认: {action.name} (输入 Y/N)"

                if self._stop:
                    return "已中断"

                result = self._dispatcher.dispatch(action)
                self._store_tool_result(action, result)

                if on_progress:
                    status = "OK" if result.status.value == "success" else "FAIL"
                    preview = (result.data or result.error)[:2000]
                    on_progress(f"  -> {status}: {preview}")

                decision = self._feedback_loop.process(result, action.name, retry_count)

                if decision.action == RetryAction.CONTINUE:
                    user_input = f"工具 {action.name} 执行完成。结果: {result.data or result.error}"
                    self._store_history(user_input, "")
                    retry_count = 0
                    continue
                elif decision.action in (RetryAction.RETRY, RetryAction.AUTO_FIX):
                    retry_count += 1
                    feedback = self._feedback_loop.build_feedback(result, action.name)
                    user_input = (
                        f"Feedback: {feedback.summary}\n"
                        f"Details: {feedback.details}\n"
                        f"Suggestion: {feedback.suggestion}\n\n"
                        f"请修复问题后重试。"
                    )
                    self._store_history(user_input, "")
                    continue
                elif decision.action == RetryAction.HITL:
                    return f"需要人工介入: {decision.reason}"
                elif decision.action == RetryAction.STOP:
                    return f"已停止: {decision.reason}"

        except KeyboardInterrupt:
            return "[已中断] 用户中断了操作"

        if self._stop:
            return "已中断"
        return "已停止: 达到最大迭代次数"

    def _store_history(self, user_input: str, assistant_response: str):
        history = self._session.load("history") or []
        history.append({"role": "user", "content": user_input})
        if assistant_response:
            history.append({"role": "assistant", "content": assistant_response})
        self._session.save("history", history)

    def _store_assistant(self, content: str):
        history = self._session.load("history") or []
        history.append({"role": "assistant", "content": content})
        self._session.save("history", history)

    def _store_tool_result(self, action, result):
        history = self._session.load("history") or []
        status = "成功" if result.status.value == "success" else "失败"
        history.append({"role": "assistant", "content": f"工具 {action.name} 执行完成。结果: [{status}] {result.data or result.error}"})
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