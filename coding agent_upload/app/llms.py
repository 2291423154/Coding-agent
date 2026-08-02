"""统一 LLM 接口 — 对标 TravelAgent 的 llms.py，支持 4 种后端

通过 LLM_TYPE 环境变量切换后端，换模型只改配置不改代码：
- openai: OpenAI 兼容端点（阿里百炼等）
- qwen: 阿里 DashScope 原生
- oneapi: OneAPI 代理
- ollama: 本地 Ollama
"""
import os
import logging

from langchain_openai import ChatOpenAI

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

logger = logging.getLogger(__name__)

# 模型配置（从环境变量读取，对齐 TravelAgent）
MODEL_CONFIGS = {
    "openai": {
        "base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        "api_key": os.getenv("OPENAI_API_KEY", ""),
        "chat_model": os.getenv("OPENAI_CHAT_MODEL", "deepseek-v4-flash"),
    },
    "qwen": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": os.getenv("DASHSCOPE_API_KEY", ""),
        "chat_model": os.getenv("QWEN_CHAT_MODEL", "qwen-max"),
    },
    "oneapi": {
        "base_url": os.getenv("ONEAPI_BASE_URL", "http://localhost:3000/v1"),
        "api_key": os.getenv("ONEAPI_API_KEY", ""),
        "chat_model": os.getenv("ONEAPI_CHAT_MODEL", "qwen-max"),
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "chat_model": os.getenv("OLLAMA_CHAT_MODEL", "llama3.1:8b"),
    },
}

DEFAULT_LLM_TYPE = "openai"


class LLMInitializationError(Exception):
    pass


# ---- Langfuse 可观测性（懒加载，未配置则跳过）----
_langfuse_client = None


def get_langfuse_client():
    """获取 Langfuse 客户端（只初始化一次）"""
    global _langfuse_client
    if _langfuse_client is not None:
        return _langfuse_client
    pk = os.getenv("LANGFUSE_PUBLIC_KEY")
    sk = os.getenv("LANGFUSE_SECRET_KEY")
    if not pk or not sk:
        return None
    try:
        from langfuse import Langfuse
        _langfuse_client = Langfuse(
            public_key=pk,
            secret_key=sk,
            host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        )
        logger.info("Langfuse 客户端初始化成功")
    except Exception as e:
        logger.warning(f"Langfuse 初始化失败（跳过）: {e}")
        _langfuse_client = None
    return _langfuse_client


def get_llm_type() -> str:
    return os.getenv("LLM_TYPE", DEFAULT_LLM_TYPE)


def create_llm(tools: list = None) -> ChatOpenAI:
    """创建 LLM 实例（换模型只改环境变量）。tools 为工具 schema 列表。"""
    llm_type = get_llm_type()
    if llm_type not in MODEL_CONFIGS:
        raise LLMInitializationError(f"不支持的 LLM 类型: {llm_type}")

    config = MODEL_CONFIGS[llm_type]

    if not config["api_key"]:
        raise LLMInitializationError(f"LLM 类型 {llm_type} 缺少 API Key，请在 .env 配置")

    # ollama 本地无需真实 key
    if llm_type == "ollama":
        config["api_key"] = "ollama"

    kwargs = dict(
        base_url=config["base_url"],
        api_key=config["api_key"],
        model=config["chat_model"],
        temperature=0,
        timeout=60,
        max_retries=2,
    )
    if tools:
        kwargs["tools"] = tools

    llm = ChatOpenAI(**kwargs)
    logger.info(f"初始化 LLM: {llm_type} / {config['chat_model']}")
    return llm
