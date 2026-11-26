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
REDIS_CONNECT_TIMEOUT_SECONDS = 2.0
REDIS_SOCKET_TIMEOUT_SECONDS = 2.0


def get_redis() -> "Redis":
    """获取 Redis 异步客户端（单例，惰性连接）。"""
    global _client
    if Redis is None:
        raise RuntimeError("redis 包未安装，请执行 pip install -r requirements.txt")
    if _client is None:
        _client = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=REDIS_CONNECT_TIMEOUT_SECONDS,
            socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
            health_check_interval=30,
        )
        logger.info("Redis 客户端已初始化 (惰性连接)")
    return _client


async def redis_available() -> bool:
    """探测 Redis 是否可用（用于优雅降级）。"""
    try:
        await get_redis().ping()
        return True
    except Exception:
        return False


async def close_redis() -> None:
    """Release the optional shared client on application shutdown."""
    global _client
    client, _client = _client, None
    if client is None:
        return
    try:
        await client.aclose()
    except Exception as exc:  # noqa: BLE001
        logger.warning("关闭 Redis 客户端失败 error_type={}", type(exc).__name__)
