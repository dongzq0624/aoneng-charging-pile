"""SSE / API 速率限制：Redis 分布式 + asyncio dict 本地降级双模式。

模式选择：
  1. 如果 redis.asyncio 可用且 REDIS_URL 可连接 → Redis INCR + EXPIRE 原子计数（多实例安全）
  2. 否则 → 降级到进程内 asyncio dict（单实例足够）

策略：默认 60 req / 分钟 / session_id，超限返回 429。
仅对 /api/chat/stream 生效（智能助手 SSE 端点）。
"""
from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Awaitable, Callable

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.core.logging import get_logger

logger = get_logger(__name__)

# ── 配置（默认值与 settings 对齐；运行时以 settings 为准，支持环境变量调整）──
RATE_LIMIT_PER_MINUTE = 60
RATE_LIMIT_WINDOW_SECONDS = 60
_SSE_PATH_MARKERS = ("/chat/stream",)


def _current_limits() -> tuple[int, int]:
    """从 settings 读取当前限流配置（每分钟上限 / 窗口秒数）。"""
    try:
        from app.core.config import settings

        return int(settings.RATE_LIMIT_PER_MINUTE), int(settings.RATE_LIMIT_WINDOW_SECONDS)
    except Exception:  # noqa: BLE001
        return RATE_LIMIT_PER_MINUTE, RATE_LIMIT_WINDOW_SECONDS

# ============================================================================
# 存储后端选择（启动时自动检测一次 + 每 60s 周期性重连检测）
# ============================================================================

_redis_client = None
_use_redis: bool = False
_last_redis_check: float = 0.0
_REDIS_CHECK_INTERVAL: float = 60.0  # 秒

async def _try_enable_redis() -> None:
    """尝试连接 Redis，成功则切换到分布式限速模式。失败静默降级。"""
    global _redis_client, _use_redis, _last_redis_check
    try:
        from app.core.config import settings
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
 # 心跳检测
        await _redis_client.ping()
        _use_redis = True
        _last_redis_check = time.monotonic()
        import logging
        logging.getLogger(__name__).info("RateLimit 启用 Redis 分布式模式")
    except Exception:
 # 任何失败都静默降级 — 速率限制不是核心功能
        _use_redis = False
        _redis_client = None
        _last_redis_check = time.monotonic()


async def _periodic_redis_check() -> None:
    """周期性 Redis 可用性检测。
    每 _REDIS_CHECK_INTERVAL 秒检测一次，如果 Redis 从不可用恢复到可用则切回分布式模式。
    在 middleware 每次调用时轻量检查 last_check 时间，到期后触发实际 ping。
    """
    global _last_redis_check
    now = time.monotonic()
    if now - _last_redis_check < _REDIS_CHECK_INTERVAL:
        return  # 还没到检测周期
    _last_redis_check = now
    await _try_enable_redis()

# ============================================================================
# 后端 1：Redis 分布式（多实例安全）
# ============================================================================

async def _redis_acquire(key: str) -> bool:
    """Redis 原子计数 + 窗口过期。"""
    assert _redis_client is not None
    limit, window = _current_limits()
    redis_key = f"rl:{key}"
 # INCR + EXPIRE = 原子窗口
    count = await _redis_client.incr(redis_key)
    if count == 1:
        await _redis_client.expire(redis_key, window)
    return count <= limit

# ============================================================================
# 后端 2：asyncio dict 本地降级（单实例）
# ============================================================================

class _SlidingWindow:
    __slots__ = ("timestamps",)

    def __init__(self) -> None:
        self.timestamps: list[float] = []

    def _prune(self, now: float, window: int) -> None:
        cutoff = now - window
        while self.timestamps and self.timestamps[0] < cutoff:
            self.timestamps.pop(0)

    def acquire(self, limit: int, window: int) -> bool:
        now = time.monotonic()
        self._prune(now, window)
        if len(self.timestamps) >= limit:
            return False
        self.timestamps.append(now)
        return True

_windows: dict[str, _SlidingWindow] = defaultdict(_SlidingWindow)
_lock = asyncio.Lock()

async def _local_acquire(key: str) -> bool:
    limit, window = _current_limits()
    async with _lock:
        ok = _windows[key].acquire(limit, window)
 # 定期清理
        if len(_windows) > 10_000:
            now = time.monotonic()
            stale = [k for k, w in _windows.items()
                     if w.timestamps and (now - w.timestamps[-1]) > window * 2]
            for k in stale[:500]:
                _windows.pop(k, None)
    return ok

# ============================================================================
# 中间件
# ============================================================================

def _client_key(request: Request) -> str:
    sid = request.query_params.get("session_id")
    if sid:
        return f"sid:{sid}"
    ip = request.client.host if request.client else "unknown"
    return f"ip:{ip}"

class RateLimitMiddleware(BaseHTTPMiddleware):
    """SSE / API 速率限制中间件。

    - 启动时自动检测 Redis，可用则用分布式模式（多实例安全）
    - 无 Redis 则降级到进程内 asyncio dict（单实例足够）
    - 仅对 `/api/chat/stream` 生效
    """

 # 模块级初始化标记：首次 dispatch 前调用 _try_enable_redis
    _initialized = False
    _init_lock = asyncio.Lock()

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        global _use_redis
 # 首次调用时尝试启用 Redis（只跑一次）
        if not RateLimitMiddleware._initialized:
            async with RateLimitMiddleware._init_lock:
                if not RateLimitMiddleware._initialized:
                    await _try_enable_redis()
                    RateLimitMiddleware._initialized = True

 # 周期性 Redis 可用性重连检测（每 60s ping 一次，轻量，到期才触发实际 ping）
        await _periodic_redis_check()

        path = request.url.path
        is_sse = any(marker in path for marker in _SSE_PATH_MARKERS)
        if not is_sse:
            return await call_next(request)

        key = _client_key(request)
        if _use_redis:
            try:
                ok = await _redis_acquire(key)
            except Exception as exc:  # noqa: BLE001
                # 连接断开/事件循环失效等任何 Redis 故障都不得阻断请求：
                # 立即降级本地窗口，等待下一次周期检测重新连回分布式模式
                logger.warning("Redis 限流调用失败，降级本地窗口: {}", exc)
                _use_redis = False
                ok = await _local_acquire(key)
        else:
            ok = await _local_acquire(key)

        if not ok:
            limit, _window = _current_limits()
            return JSONResponse(
                status_code=429,
                content={
                    "code": 429,
                    "message": f"请求过于频繁（每分钟上限 {limit} 次），请稍后再试。",
                },
            )

        return await call_next(request)
