"""CodingAgent CLI 前端 — 外层 follow-up 循环（消息驱动 + 事件驱动）"""
import os
import sys

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app.agent import Agent
from app.memory import SessionStore
from app.settings import SettingsManager
from app.events import EventsWatcher, create_event


def main():
    workspace = os.getenv("WORKSPACE", os.getcwd())
    agent = Agent(workspace)
    store = SessionStore(workspace)
    settings = SettingsManager(workspace)

    print("=" * 50)
    print("  CodingAgent — AI 编程助手（自研双循环框架）")
    print(f"  工作区: {workspace}")
    print(f"  模型: {os.getenv('OPENAI_CHAT_MODEL', 'deepseek-v4-flash')}")
    print("  命令: exit退出 / auto自动批准 / new清空 / event定时任务 / set设置 / log历史")
    print("=" * 50)

    auto_approve = os.getenv("AUTO_APPROVE", "false").lower() == "true"

    # 事件监视器：定时任务触发时真正执行 Agent
    def on_event(text: str):
        print(f"\n[events] ⏰ 定时任务触发: {text}")
        result = agent.run(text, thread_id="event-triggered")
        print(f"[events] ✅ {result['answer'][-80:]}")

    watcher = EventsWatcher(workspace, on_event=on_event)
    watcher.start()

    while True:
        try:
            task = input("\n🎯 任务> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break

        if not task:
            continue
        if task == "exit":
            print("再见！")
            break
        if task == "auto":
            auto_approve = not auto_approve
            os.environ["AUTO_APPROVE"] = "true" if auto_approve else "false"
            print(f"自动批准已{'开启' if auto_approve else '关闭'}")
            continue
        if task == "new":
            store.clear()
            print("会话已清空")
            continue
        if task == "event":
            text = input("  任务内容> ").strip()
            ev_type = input("  类型 (immediate/one-shot/periodic)> ").strip() or "immediate"
            if ev_type == "one-shot":
                at = input("  触发时间 (YYYY-MM-DDTHH:MM:SS)> ").strip()
                path = create_event(workspace, "one-shot", text, at=at)
            elif ev_type == "periodic":
                schedule = input("  每日时间 (HH:MM)> ").strip()
                path = create_event(workspace, "periodic", text, schedule=schedule)
            else:
                path = create_event(workspace, "immediate", text)
            print(f"已创建事件: {path}")
            continue
        if task == "set":
            key = input("  设置项> ").strip()
            value = input("  值> ").strip()
            settings.set(key, value)
            print(f"已设置: {key} = {value}")
            continue
        if task == "log":
            from app.memory import LogStore
            log = LogStore(workspace)
            for entry in log.recent(20):
                role = "🤖" if entry["isBot"] else "👤"
                print(f"  {role} [{entry['date']}] {entry['text'][:60]}")
            continue

        print("\n🤖 Agent 开始工作...\n")
        try:
            result = agent.run(task, thread_id="default")
            print("\n" + "=" * 30)
            print("📋 结果:")
            print(result["answer"])
            if result["tool_trace"]:
                print(f"\n[工具调用链] {' → '.join(result['tool_trace'])}")
        except Exception as e:
            print(f"\n❌ 执行出错: {e}")


if __name__ == "__main__":
    main()
