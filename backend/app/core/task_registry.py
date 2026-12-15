"""运行中 Task 注册器 — 支持跨实例取消。

★ 2026-12-15：修复 P2 剩余的运行中 task 映射 + 取消请求跨实例。

架构：
  进程内 dict（session_id → asyncio.Task）—— 本机实例上的活跃 SSE 生成器
  Redis Set（aoneng:active_sessions）—— 分布式共享的活跃 session 集合
  Redis String（aoneng:cancel:{session_id} = 1）—— 取消信号（TTL 30s）

取消流程：
  POST /chat/cancel → 设 Redis cancel flag → 如果本机有这个 session 的 task，直接 task.cancel()
  SSE 生成器每 yield 前检查 Redis cancel flag → 发现则抛 CancelledError

Redis 不可用时：纯进程内降级（cancel 只能本机生效，手动部署单实例完全够用）。
"""
from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

logger = __import__("logging").getLogger(__name__)

_REDIS_ACTIVE_SET = "aoneng:active_sessions"
_REDIS_CANCEL_PREFIX = "aoneng:cancel:"
_CANCEL_FLAG_TTL = 30


class TaskRegistry:
    """进程内活跃 SSE task 注册表 + Redis 分布式取消信号。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[str, asyncio.Task] = {}
        self._users: dict[str, int] = {}  # session_id → user_id（校验 cancel 权限用）

    # ── 注册 / 注销 ──────────────────────────────────────

    def register(self, session_id: str, task: asyncio.Task, user_id: int) -> None:
        """注册一个活跃 SSE stream 任务。"""
        with self._lock:
            self._tasks[session_id] = task
            self._users[session_id] = user_id
        # Redis 标记（静默降级）
        self._redis_sadd(session_id)

    def unregister(self, session_id: str) -> None:
        """任务结束后注销。"""
        with self._lock:
            self._tasks.pop(session_id, None)
            self._users.pop(session_id, None)
        self._redis_srem(session_id)

    # ── 查询 ─────────────────────────────────────────────

    def get_task(self, session_id: str) -> asyncio.Task | None:
        with self._lock:
            return self._tasks.get(session_id)

    def get_user_id(self, session_id: str) -> int | None:
        with self._lock:
            return self._users.get(session_id)

    def active_count(self) -> int:
        with self._lock:
            return len(self._tasks)

    # ── 取消 ──────────────────────────────────────────────

    async def cancel(self, session_id: str, user_id: int | None = None) -> bool:
        """取消指定 session 的 SSE 流。

        1. 先设 Redis cancel flag（跨实例可见）
        2. 如果本机有这个 session 的 task，直接 task.cancel()
        返回：是否成功发出取消信号
        """
        # 权限校验：如果提供了 user_id，必须匹配
        local_uid = self.get_user_id(session_id)
        if local_uid is not None and user_id is not None and local_uid != user_id:
            logger.warning("[TaskRegistry] cancel 拒绝: session={} user_id不匹配 req={} actual={}", session_id, user_id, local_uid)
            return False

        # 2a) 本机 task 直接 cancel
        task = self.get_task(session_id)
        if task and not task.done():
            task.cancel()
            logger.info("[TaskRegistry] 本机 task.cancel() session={}", session_id)

        # 2b) Redis flag（其他实例也能看到）
        await self._redis_set_cancel(session_id)

        return True

    async def is_cancelled(self, session_id: str) -> bool:
        """检查取消信号（生成器每 yield 前调）。"""
        # 先查本机 task 是否被 cancel（最快捷）
        task = self.get_task(session_id)
        if task and task.cancelled():
            return True
        # 再查 Redis
        return await self._redis_get_cancel(session_id)

    # ── Redis 辅助（静默降级） ─────────────────────────────

    async def _redis_available(self) -> bool:
        try:
            from app.core.redis import redis_available
            return await redis_available()
        except Exception:
            return False

    def _redis_sadd(self, session_id: str) -> None:
        async def _do():
            try:
                from app.core.redis import get_redis
                if await self._redis_available():
                    await get_redis().sadd(_REDIS_ACTIVE_SET, session_id)
            except Exception:
                pass
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(_do())
        except Exception:
            pass

    def _redis_srem(self, session_id: str) -> None:
        async def _do():
            try:
                from app.core.redis import get_redis
                if await self._redis_available():
                    await get_redis().srem(_REDIS_ACTIVE_SET, session_id)
            except Exception:
                pass
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(_do())
        except Exception:
            pass

    async def _redis_set_cancel(self, session_id: str) -> None:
        try:
            from app.core.redis import get_redis
            if await self._redis_available():
                await get_redis().setex(f"{_REDIS_CANCEL_PREFIX}{session_id}", _CANCEL_FLAG_TTL, "1")
        except Exception:
            pass

    async def _redis_get_cancel(self, session_id: str) -> bool:
        try:
            from app.core.redis import get_redis
            if await self._redis_available():
                val = await get_redis().get(f"{_REDIS_CANCEL_PREFIX}{session_id}")
                return val is not None
        except Exception:
            pass
        return False


# 单例
_registry = TaskRegistry()


def get_task_registry() -> TaskRegistry:
    return _registry
