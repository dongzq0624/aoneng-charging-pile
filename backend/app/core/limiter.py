"""slowapi 限流（基于内存；生产可切 Redis 存储）。"""
from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

# 内存存储：单实例足够；多实例时改用 RedisStorage（见 slowapi 文档）
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"],
    enabled=True,
)
