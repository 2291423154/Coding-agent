"""CodingAgent — ReAct Agent（使用原生 Function Calling）

改动说明（从文本化 [TOOL] JSON 协议 → Function Calling）：
1. LLM 通过 create_llm(tools=[...]) 传入工具 schema，不再把工具描述写在 Prompt 里
2. LLM 返回 AIMessage，其 .tool_calls 是结构化数据，不再需要 _parse_tool_call() 解析文本
3. 工具执行结果用 ToolMessage 回填，不再拼接 [TOOL_RESULT] 文本
4. 消息流使用 LangChain 消息对象（SystemMessage / HumanMessage / AIMessage / ToolMessage）

兼容性：
- 保持 Agent.run() 公共接口不变，CLI / 飞书 / 评估脚本无需改动
- 保持 tools.py / memory.py / sandbox.py / settings.py / events.py 全部不动
"""
import os
import json
import logging

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage

from .llms import create_llm, get_langfuse_client
from .tools import get_tools
from .prompts import build_system_prompt
from .memory import MemoryStore, SessionStore, LogStore
from .settings import SettingsManager

# Langfuse 装饰器（手动埋点：用 @observe 直接标注关键节点，
# 不依赖 LangChain/LangGraph 的自动 CallbackHandler 机制）
try:
    from langfuse import observe
except ImportError:
    def observe(*args, **kwargs):
        def wrapper(fn):
            return fn
        return wrapper  # 未安装时降级为普通函数

logger = logging.getLogger(__name__)

WORKSPACE = os.getenv("WORKSPACE", os.getcwd())


def _dict_to_message(msg: dict):
    """把 SessionStore 存的 dict 转为 LangChain 消息对象。

    SessionStore 里的历史是 {"role": "...", "content": "..."} 格式的纯 dict。
    Function Calling 需要 LangChain 消息对象才能正常走 tool_calls 流程。
    """
    role = msg.get("role", "")
    content = msg.get("content", "")
    if role == "user":
        return HumanMessage(content=content)
    elif role == "assistant":
        return AIMessage(content=content)
    elif role == "system":
        return SystemMessage(content=content)
    elif role == "tool":
        return ToolMessage(
            content=content,
            tool_call_id=msg.get("tool_call_id", ""),
            name=msg.get("name", ""),
        )
    # 兜底：未知 role 当用户消息处理
    return HumanMessage(content=content)


class Agent:
    """Agent — 内层 ReAct 循环（Function Calling 版本）"""

    def __init__(self, workspace: str = None):
        self.workspace = workspace or WORKSPACE
        # 工具列表 + name → tool 映射
        self.tools = get_tools()
        self.tool_map = {t.name: t for t in self.tools}
        # LLM 实例（绑定工具 schema → Function Calling）
        self.llm = create_llm(tools=self.tools)
        # 记忆 / 日志 / 设置
        self.memory = MemoryStore(self.workspace)
        self.log = LogStore(self.workspace)
        self.settings = SettingsManager(self.workspace)
        self.max_tool_calls = 10

    @observe()
    def _execute_tool(self, name: str, args: dict) -> str:
        """执行工具，返回结果字符串。"""
        if name not in self.tool_map:
            return f"未知工具: {name}，可用工具: {list(self.tool_map.keys())}"
        try:
            result = self.tool_map[name].invoke(args)
            return str(result)
        except Exception as e:
            return f"工具执行失败: {e}"

    @observe(as_type="agent")
    def run(self, task: str, thread_id: str = "default", max_tool_calls: int = None) -> dict:
        """执行一次任务，返回 {answer, tool_trace, stop_reason}。

        ReAct 循环：
        1. 组装 System Prompt（工作环境 + 记忆 + 设置）→ 不再包含工具描述
        2. 加载会话历史（dict → LangChain 消息对象）
        3. LLM 通过 Function Calling 决定是否调工具（response.tool_calls）
        4. 有工具调用 → 执行 → ToolMessage 回填 → 继续循环
        5. 无工具调用 → 最终回答，结束
        """
        max_calls = max_tool_calls if max_tool_calls is not None else self.max_tool_calls

        # ── System Prompt（不含工具描述——工具走 Function Calling 的 tools 参数）──
        memory_text = self.memory.load()
        settings_text = self.settings.load_prompt()
        sys_prompt = build_system_prompt(self.workspace, memory_text, settings_text)

        # ── 会话历史（dict → LangChain 消息对象）──
        store = SessionStore(self.workspace, thread_id)
        messages = [SystemMessage(content=sys_prompt)]
        for msg in store.load_messages():
            messages.append(_dict_to_message(msg))
        messages.append(HumanMessage(content=task))

        tool_trace = []
        stop_reason = "completed"
        answer = ""

        # ── 熔断状态 ──
        consecutive_failures = 0       # 连续失败次数
        repeat_count = 0               # 相同调用重复次数
        last_call_key = None           # 上一次调用的 (工具名, 参数JSON)

        # ── 内层 ReAct 循环 ──
        for step in range(max_calls):
            # ① 调 LLM（tools 已绑定，LLM 返回 AIMessage 含 .tool_calls）
            response = self.llm.invoke(messages)
            messages.append(response)

            # ② 没有 tool_calls → 最终回答
            if not response.tool_calls:
                stop_reason = "completed"
                answer = response.content or ""
                break

            # ③ 有 tool_calls → 逐个执行，结果用 ToolMessage 回填
            should_break = False
            for tc in response.tool_calls:
                name = tc["name"]
                args = tc["args"]
                tool_trace.append(name)

                # ── 熔断检测 1：相同工具+参数连续重复 3 次 ──
                call_key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
                if call_key == last_call_key:
                    repeat_count += 1
                    if repeat_count >= 3:
                        answer = (
                            f"自动熔断：{name} 使用相同参数连续调用了 3 次，"
                            f"Agent 可能陷入循环。"
                        )
                        stop_reason = "circuit_breaker_repeat"
                        should_break = True
                        break
                else:
                    repeat_count = 0
                last_call_key = call_key

                # ── 执行工具 ──
                result = self._execute_tool(name, args)

                # ── 熔断检测 2：连续 3 次工具调用返回错误 ──
                result_str = str(result)
                if any(kw in result_str for kw in ["失败", "不存在", "错误", "PermissionError"]):
                    consecutive_failures += 1
                    if consecutive_failures >= 3:
                        answer = (
                            f"自动熔断：连续 {consecutive_failures} 次工具调用返回错误，"
                            f"Agent 可能在不存在的文件或无效的操作上反复重试。"
                        )
                        stop_reason = "circuit_breaker_failure"
                        should_break = True
                        break
                else:
                    consecutive_failures = 0

                messages.append(ToolMessage(
                    content=result_str,
                    tool_call_id=tc["id"],
                    name=name,
                ))

            if should_break:
                break
        else:
            stop_reason = "tool_limit"
            answer = f"超过 {max_calls} 次工具调用上限"

        # ── Langfuse flush（确保 trace 上传）──
        lf = get_langfuse_client()
        if lf:
            try:
                lf.flush()
            except Exception:
                pass

        # ── 持久化（SessionStore 仍存 dict，兼容旧数据）──
        store.append("user", task)
        store.append("assistant", answer)
        self.log.log_message("user", task, is_bot=False)
        self.log.log_message("assistant", answer, is_bot=True)

        return {"answer": answer, "tool_trace": tool_trace, "stop_reason": stop_reason}
