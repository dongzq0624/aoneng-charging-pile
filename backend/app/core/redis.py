"""Redis 客户端（会话缓存 / 限流 / 分布式锁）。

连接惰性建立（首次命令才连接），应用启动不依赖 Redis 可用。
"""
from __future__ import annotations

from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

try:
    from redis.asyncio import Redis  # type: ignore
except Exception:  # pragma: no cover - redis 缺失时降级
    Redis = None  # type: ignore

_client: Optional["Redis"] = None


def get_redis() -> "Redis":
    """获取 Redis 异步客户端（单例，惰性连接）。"""
    global _client
    if Redis is None:
        raise RuntimeError("redis 包未安装，请执行 pip install -r requirements.txt")
    if _client is None:
        _client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
        logger.info("Redis 客户端已初始化 (惰性连接)")
    return _client


async def redis_available() -> bool:
    """探测 Redis 是否可用（用于优雅降级）。"""
    try:
        await get_redis().ping()
        return True
    except Exception:
        return False
