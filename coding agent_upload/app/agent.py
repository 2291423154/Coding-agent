"""CodingAgent 自研 Agent 框架 — 双循环（完全自研，不依赖 LangGraph）

核心思路：
1. 工具描述注入 System Prompt（不依赖框架的 tools 集成）
2. LLM 返回 JSON 格式的工具调用（自己解析）
3. 执行工具 → 结果回填 → 继续循环

消息结构（手动组装，兼容任何 OpenAI 兼容端点）：
- system: System Prompt（含工具说明 + 记忆 + 设置）
- user: 用户任务
- assistant + tool_calls: LLM 决定调工具
- tool: 工具执行结果
"""
import os
import json
import re
import logging

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from .llms import create_llm, get_langfuse_client
from .tools import get_tools
from .prompts import build_system_prompt, build_tools_prompt
from .memory import MemoryStore, SessionStore, LogStore
from .settings import SettingsManager

# Langfuse 装饰器（自研框架手动埋点）
try:
    from langfuse import observe
except ImportError:
    def observe(*args, **kwargs):
        def wrapper(fn):
            return fn
        return wrapper  # 未安装时降级为普通函数

logger = logging.getLogger(__name__)

WORKSPACE = os.getenv("WORKSPACE", os.getcwd())

# 工具注册表：name → function
TOOLS = {t.name: t for t in get_tools()}


class Agent:
    """自研 Agent — 内层 ReAct 循环"""

    def __init__(self, workspace: str = None):
        self.workspace = workspace or WORKSPACE
        self.llm = create_llm()  # 不传 tools，工具说明在 Prompt 里
        self.memory = MemoryStore(self.workspace)
        self.log = LogStore(self.workspace)
        self.settings = SettingsManager(self.workspace)
        self.max_tool_calls = 10

    @observe()
    def _call_llm(self, messages: list[dict]) -> str:
        """调用 LLM，返回原始文本（Langfuse observe 自动记录）"""
        response = self.llm.invoke(messages)
        return response.content or ""

    def _parse_tool_call(self, text: str) -> list[dict]:
        """从 LLM 输出中解析工具调用。
        LLM 输出格式：[TOOL] {"name": "bash", "arguments": {"command": "..."}}
        用 json.JSONDecoder.raw_decode 提取完整 JSON（比手写括号配对更稳）
        """
        calls = []
        decoder = json.JSONDecoder()
        for m in re.finditer(r'\[TOOL\]', text):
            start = text.find('{', m.end())
            if start == -1:
                continue
            try:
                data, end = decoder.raw_decode(text, start)
                if isinstance(data, dict) and "name" in data:
                    calls.append({"name": data["name"], "arguments": data.get("arguments", {})})
            except (json.JSONDecodeError, ValueError):
                # raw_decode 失败则尝试标准 json.loads（可能有多余字符）
                try:
                    data = json.loads(text[start:])
                    calls.append({"name": data["name"], "arguments": data.get("arguments", {})})
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
        return calls

    @observe()
    def _execute_tool(self, name: str, args: dict) -> str:
        """执行工具，返回结果字符串（Langfuse observe 自动记录）"""
        if name not in TOOLS:
            return f"未知工具: {name}，可用工具: {list(TOOLS.keys())}"
        try:
            result = TOOLS[name].invoke(args)
            return str(result)
        except Exception as e:
            return f"工具执行失败: {e}"

    @observe(as_type="agent")
    def run(self, task: str, thread_id: str = "default", max_tool_calls: int = None) -> dict:
        """外层 follow-up 入口：执行一次任务。
        返回 {answer, tool_trace}
        """
        max_calls = max_tool_calls or self.max_tool_calls

        # System Prompt（含记忆 + 设置 + 工具说明）
        memory_text = self.memory.load()
        settings_text = self.settings.load_prompt()
        sys_prompt = build_system_prompt(self.workspace, memory_text, settings_text)
        tools_prompt = build_tools_prompt(TOOLS)

        # 会话历史
        store = SessionStore(self.workspace, thread_id)
        messages = [{"role": "system", "content": sys_prompt + tools_prompt}]
        messages += store.load_messages()
        messages.append({"role": "user", "content": task})

        tool_trace = []
        stop_reason = "completed"
        answer = ""

        # 内层 ReAct 循环（LLM/工具调用由 @observe 自动记录到 Langfuse）
        for step in range(max_calls):
            text = self._call_llm(messages)
            tool_calls = self._parse_tool_call(text)

            if not tool_calls:
                # 没有工具调用 = 最终回答（去掉可能的思考过程）
                stop_reason = "completed"
                answer = self._clean_answer(text)
                break

            # 有工具调用：执行并回填
            for tc in tool_calls:
                name = tc["name"]
                args = tc["arguments"]
                tool_trace.append(name)
                result = self._execute_tool(name, args)
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content": f"[TOOL_RESULT {name}]\n{result}"})
        else:
            stop_reason = "tool_limit"
            answer = f"超过 {max_calls} 次工具调用上限"

        # 确保 Langfuse trace 上传
        lf = get_langfuse_client()
        if lf:
            try:
                lf.flush()
            except Exception:
                pass

        # 持久化
        store.append("user", task)
        store.append("assistant", answer)
        self.log.log_message("user", task, is_bot=False)
        self.log.log_message("assistant", answer, is_bot=True)

        return {"answer": answer, "tool_trace": tool_trace, "stop_reason": stop_reason}

    def _clean_answer(self, text: str) -> str:
        """清理最终回答（去掉 [TOOL] 标记残留）"""
        text = re.sub(r'\[TOOL\].*?\n', '', text, flags=re.DOTALL)
        return text.strip()
