"""CodingAgent 配置文件"""
import os
from dotenv import load_dotenv

# 加载项目根目录 .env（如果存在）
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


class Config:
    # LLM 配置
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "deepseek-v4-flash")

    # Agent 限制
    MAX_TOOL_CALLS = 10        # 单次任务最大工具调用次数
    MAX_WORKSPACE_FILES = 200  # 工作区最大文件数（防止递归扫描爆炸）

    # 会话持久化
    SESSION_DIR = os.path.join(os.path.dirname(__file__), "sessions")
    SESSION_FILE = "context.jsonl"
