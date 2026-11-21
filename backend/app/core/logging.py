"""Loguru 结构化日志，按 session_id / trace_id 串联全链路。"""
from __future__ import annotations

import sys
from typing import Optional

from loguru import logger

from app.core.config import settings

_configured = False


def setup_logging() -> None:
    """初始化日志（应用启动时调用一次）。"""
    global _configured
    if _configured:
        return
    logger.remove()
    level = "DEBUG" if settings.DEBUG else "INFO"
    logger.add(
        sys.stdout,
        level=level,
        enqueue=True,
        backtrace=settings.DEBUG,
        diagnose=settings.DEBUG,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{extra[session_id]}</cyan> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
    )
    # 默认上下文字段
    logger.configure(extra={"session_id": "-", "trace_id": "-"})
    _configured = True


def get_logger(name: Optional[str] = None):
    """获取带模块名的 logger。"""
    setup_logging()
    if name:
        return logger.bind(module=name)
    return logger


def bind_session(session_id: str):
    """为当前上下文绑定会话 ID，日志自动携带。"""
    return logger.bind(session_id=session_id)
