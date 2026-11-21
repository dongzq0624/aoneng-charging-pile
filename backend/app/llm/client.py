"""统一 LLM Client：按任务路由 / 主备降级（方案 8.1）。DeepSeek 走 OpenAI 兼容接口。"""
from __future__ import annotations

from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_client = None


def _get_client():
    global _client
    if _client is not None:
        return _client
    try:
        from openai import AsyncOpenAI  # type: ignore

        _client = AsyncOpenAI(api_key=settings.DEEPSEEK_API_KEY, base_url=settings.DEEPSEEK_BASE_URL)
        return _client
    except Exception as e:  # noqa: BLE001
        logger.debug("OpenAI SDK 未安装或未配置: {}", e)
        return None


async def chat(
    messages: list[dict],
    model: Optional[str] = None,
    stream: bool = False,
) -> str:
    """调用 DeepSeek。未配置/失败时返回兜底文案，保证骨架不中断。"""
    client = _get_client()
    use_model = model or settings.DEEPSEEK_CHAT_MODEL
    if client is None or not settings.DEEPSEEK_API_KEY:
        logger.debug("LLM 未配置，返回兜底响应")
        return "（LLM 未配置，此处为骨架兜底回复）"
    try:
        resp = await client.chat.completions.create(model=use_model, messages=messages, stream=stream)
        if stream:
            # 流式由调用方自行迭代；此处返回占位
            return ""
        return resp.choices[0].message.content or ""
    except Exception as e:  # noqa: BLE001
        logger.warning("LLM 调用失败: {}", e)
        return "（模型调用失败，请稍后重试）"
