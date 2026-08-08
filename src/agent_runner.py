import hashlib
import json

from src.core.types import Message, RetryAction, GuardResult
from src.llm.provider import LLMProvider, ChatResponse, ToolSchema
from src.llm.parser import ActionParser
from src.tools.dispatcher import ToolDispatcher
from src.guardrail.guardrail import Guardrail
from src.feedback.loop import FeedbackLoop
from src.context.builder import ContextBuilder
from src.memory.store import MemoryStore


_TOOL_RESULT_TRUNCATE_LIMIT = 2000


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
        return self._context_builder.project

    def stop(self):
        self._stop = True

    def run(self, user_input: str, on_progress=None, on_confirm=None) -> str:
        self._stop = False
        retry_count = 0
        iteration = 0
        repeat_count = 0
        last_fingerprint = None
        # 去重标志仅在整个会话的首次 build（run() 前 history 为空）为 True：
        # 首次 _store_history 与 build 追加的是同一份输入，跳过追加避免双写；
        # 此后（含跨 run 的相同输入）一律照常追加，否则用户重复请求会被 builder 去重吞掉
        first_build = not (self._session.load("history") or [])
        self._store_history(user_input, "")

        try:
            while not self._stop and iteration < self._max_iterations:
                iteration += 1

                context = self._context_builder.build(
                    user_input, skip_if_last_duplicate=first_build
                )
                first_build = False
                response = self._provider.chat(context, self._build_tool_schemas())
                action = self._parser.parse(response)

                if isinstance(action, Message):
                    if action.content:
                        self._store_assistant(action.content)
                        return action.content
                    # 空响应不代表任务完成，返回可操作的提示而非 "Done."；
                    # 提示同样写入历史，恢复会话时模型知道上一次"没回应"
                    hint = "模型未返回有效响应，请重试或重新描述。"
                    self._store_assistant(hint)
                    return hint

                if not action.name:
                    user_input = "工具调用缺少函数名，请重新调用。"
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

                # 反环熔断：同一工具同一参数（指纹规范化，大参数以全量哈希参与）连续 3 次
                # 调用视为死循环，直接停止，避免仅靠 max_iterations 兜底
                fingerprint = self._tool_fingerprint(action)
                if fingerprint == last_fingerprint:
                    repeat_count += 1
                else:
                    last_fingerprint = fingerprint
                    repeat_count = 1
                if repeat_count >= 3:
                    self._store_assistant("检测到重复调用，停止该操作")
                    return "已停止: 检测到同一工具同一参数连续重复调用"

                result = self._dispatcher.dispatch(action)
                self._store_tool_result(action, result)

                if on_progress:
                    status = "OK" if result.status.value == "success" else "FAIL"
                    preview = (result.data or result.error)[:2000]
                    on_progress(f"  -> {status}: {preview}")

                decision = self._feedback_loop.process(result, action.name, retry_count)

                if decision.action == RetryAction.CONTINUE:
                    # 合成提示只作为下一轮 build 的 user 消息，结果详情已由
                    # _store_tool_result 以 assistant 记录保存，避免重复膨胀
                    user_input = f"工具 {action.name} 调用完成，请继续。"
                    retry_count = 0
                    continue
                elif decision.action in (RetryAction.RETRY, RetryAction.AUTO_FIX):
                    retry_count += 1
                    # 失败重试场景不参与反环熔断计数：熔断目标是 LLM 空转的
                    # "成功但重复"死环，失败重试由 retry_count/HITL 兜底
                    repeat_count = 0
                    last_fingerprint = None
                    feedback = self._feedback_loop.build_feedback(result, action.name)
                    user_input = (
                        f"Feedback: {feedback.summary}\n"
                        f"Details: {feedback.details}\n"
                        f"Suggestion: {feedback.suggestion}\n\n"
                        f"请修复问题后重试。"
                    )
                    continue
                elif decision.action == RetryAction.HITL:
                    # HITL 与护栏 HITL 同一套确认机制：等待用户决定，批准则继续
                    msg = f"需要人工介入: {decision.reason}。确认继续？"
                    if on_confirm:
                        approved = on_confirm(msg)
                        if not approved:
                            self._store_assistant(f"[用户拒绝] {action.name}")
                            return f"用户取消了操作: {action.name}"
                        # 用户批准：把决定（工具名与原因）注入下一轮上下文并重置重试计数继续循环
                        user_input = f"用户批准继续执行 {action.name}: {decision.reason}"
                        retry_count = 0
                        continue
                    self._store_assistant(f"[HITL] {action.name}")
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
        detail = (result.data or result.error) or ""
        # 大体积结果入库前截断（阈值与 on_progress 预览一致），避免历史每轮膨胀
        if len(detail) > _TOOL_RESULT_TRUNCATE_LIMIT:
            detail = detail[:_TOOL_RESULT_TRUNCATE_LIMIT] + "...(已截断)"
        history.append({"role": "assistant", "content": f"工具 {action.name} 执行完成。结果: [{status}] {detail}"})
        self._session.save("history", history)

    def _normalize_fingerprint_value(self, value, limit: int = 100):
        """指纹用参数值递归规范化：短字符串原样保留；超长字符串以全量 sha1
        参与指纹，避免仅截断前 limit 字符导致不同内容碰撞误熔断"""
        if isinstance(value, str):
            if len(value) <= limit:
                return value
            digest = hashlib.sha1(value.encode("utf-8")).hexdigest()
            return f"<sha1:{digest}>"
        if isinstance(value, dict):
            return {key: self._normalize_fingerprint_value(v, limit) for key, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._normalize_fingerprint_value(v, limit) for v in value]
        return value

    def _tool_fingerprint(self, action):
        """生成 (工具名, 参数 JSON) 指纹，用于检测同一工具同一参数的重复调用"""
        args = {key: self._normalize_fingerprint_value(value) for key, value in sorted(action.args.items())}
        return (action.name, json.dumps(args, sort_keys=True, ensure_ascii=False, default=str))

    def _build_tool_schemas(self) -> list[ToolSchema]:
        schemas = []
        for tool in self._dispatcher.list_tools():
            schemas.append(ToolSchema(
                function_name=tool.name,
                description=tool.description,
                parameters=tool.parameters,
            ))
        return schemas