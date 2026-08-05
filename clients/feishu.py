"""CodingAgent 飞书前端 — 让用户在飞书里使用 CodingAgent
参考 pi-mono 的 mom 包（ChatProvider 飞书适配）
"""
import os
import sys
import json
import threading
import logging

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app.agent import Agent
from app.memory import SessionStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# 消息分段：飞书单条消息有限长，长回复分段发送
MAX_MSG_LEN = 1500


def split_message(text: str, max_len: int = MAX_MSG_LEN) -> list[str]:
    """长消息分段（富文本/消息分段）"""
    if len(text) <= max_len:
        return [text]
    parts = []
    remaining = text
    while len(remaining) > max_len:
        # 尝试在换行处切断，避免截断代码块
        cut = remaining.rfind("\n", 0, max_len)
        if cut < max_len // 2:
            cut = max_len
        parts.append(remaining[:cut])
        remaining = remaining[cut:]
    if remaining:
        parts.append(remaining)
    return parts


def main():
    app_id = os.getenv("FEISHU_APP_ID")
    app_secret = os.getenv("FEISHU_APP_SECRET")
    if not app_id or not app_secret:
        print("请在 .env 配置 FEISHU_APP_ID 和 FEISHU_APP_SECRET")
        sys.exit(1)

    workspace = sys.argv[1] if len(sys.argv) > 1 else os.getenv("WORKSPACE", os.getcwd())
    agent = Agent(workspace)

    try:
        from lark_oapi.ws import Client as WSClient
        from lark_oapi.event.dispatcher_handler import EventDispatcherHandler
        from lark_oapi.api.im.v1 import CreateMessageRequest, CreateMessageRequestBody
        from lark_oapi.api.im.v1.model.p2_im_message_receive_v1 import P2ImMessageReceiveV1
        from lark_oapi import Client as ApiClient
    except ImportError:
        print("需要安装 lark-oapi：pip install lark-oapi")
        sys.exit(1)

    print("=" * 50)
    print("  CodingAgent — 飞书 Bot")
    print(f"  工作区: {workspace}")
    print("=" * 50)

    from lark_oapi import LogLevel
    api_client = ApiClient.builder().app_id(app_id).app_secret(app_secret).log_level(LogLevel.INFO).build()

    def reply(chat_id: str, text: str):
        """回复（自动分段）"""
        for part in split_message(text):
            try:
                req = CreateMessageRequest.builder() \
                    .receive_id_type("chat_id") \
                    .request_body(CreateMessageRequestBody.builder() \
                        .receive_id(chat_id).msg_type("text") \
                        .content(json.dumps({"text": part})) \
                        .build()) \
                    .build()
                api_client.im.v1.message.create(req)
            except Exception as e:
                logger.error(f"回复失败: {e}")

    def handle_message(event: P2ImMessageReceiveV1):
        message = event.event.message
        if not message or message.message_type != "text":
            return
        chat_id = message.chat_id
        try:
            text = json.loads(message.content).get("text", "")
        except json.JSONDecodeError:
            text = message.content or ""

        thread_id = f"feishu-{chat_id}"

        if text in ("/new", "新会话"):
            SessionStore(workspace, session_id=thread_id).clear()
            reply(chat_id, "会话已清空")
            return

        def do_task():
            reply(chat_id, "🤖 开始处理，请稍候...")
            try:
                os.environ["AUTO_APPROVE"] = "true"
                result = agent.run(text, thread_id=thread_id)
                reply(chat_id, f"✅ 完成：\n{result['answer']}")
            except Exception as e:
                reply(chat_id, f"❌ 出错: {str(e)[:200]}")

        threading.Thread(target=do_task, daemon=True).start()

    handler = EventDispatcherHandler.builder("", "").register_p2_im_message_receive_v1(handle_message).build()
    ws_client = WSClient(
        app_id=app_id, app_secret=app_secret,
        log_level=LogLevel.INFO, event_handler=handler, auto_reconnect=True,
    )
    logger.info("飞书 WebSocket 连接中...")
    ws_client.start()


if __name__ == "__main__":
    main()
