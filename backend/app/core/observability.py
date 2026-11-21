"""可观测性：Langfuse / OpenTelemetry 初始化（可选，缺失时优雅降级）。"""
from __future__ import annotations

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_langfuse = None


def init_observability() -> None:
    """应用启动时初始化追踪。未启用/未安装时不影响主流程。"""
    global _langfuse
    if not settings.LANGFUSE_ENABLED:
        logger.info("Langfuse 追踪未启用")
        return
    try:
        from langfuse import Langfuse  # type: ignore

        _langfuse = Langfuse(
            host=settings.LANGFUSE_HOST,
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
        )
        logger.info("Langfuse 已初始化")
    except Exception as e:
        logger.warning("Langfuse 初始化失败（降级为无追踪）: {}", e)
        _langfuse = None


def get_langfuse():
    return _langfuse
