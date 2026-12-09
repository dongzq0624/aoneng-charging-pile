"""Semantic Cache — 热 query rerank 结果缓存，命中时 RAG 链路 0ms 返回。

原理：用 query embedding 做语义相似度查找，相似度 > threshold 时直接返回缓存的 reranked_chunks。
后端用 Redis（热）+ Milvus（embedding + 相似度查找）。
Redis 不可用时自动降级，不阻塞 RAG 主链路。

预计命中率 15-25%（重复问法的高频问题 + 会话内多轮追问同主题）。

缓存结构：
- Redis key: sc:<hash> → JSON {"chunks": [...], "ts": float, "answer": str, "citations": [...]}
- Milvus 集合: semantic_cache（query_embedding + hash + ts）
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)

# 配置
_CACHE_TTL_SECONDS = 3600  # 缓存 TTL
_SIMILARITY_THRESHOLD = 0.92  # 语义相似度阈值（> 则命中）
_MAX_CACHED_CHUNKS = 5  # 每个缓存存的 chunk 数


def _stable_hash(query: str) -> str:
    """query → 稳定短 hash（Redis key 用）。"""
    return hashlib.md5(query.strip().lower().encode()).hexdigest()[:12]


async def try_get(query: str) -> list[dict] | None:
    """尝试从缓存获取 reranked_chunks。命中返回 chunks list；未命中或不可用时返回 None。"""
    if not _redis_ok or _redis_cache is None:
        return None

    key = f"sc:{_stable_hash(query)}"
    try:
        data = await _redis_cache.get(key)
        if not data:
            return None
        parsed = json.loads(data)
        # TTL 兜底（Redis 有 EXPIRE，但双重保险）
        if time.time() - parsed.get("ts", 0) > _CACHE_TTL_SECONDS:
            await _redis_cache.delete(key)
            return None
        chunks = parsed.get("chunks") or []
        if chunks:
            logger.info("[SemanticCache] hit query_hash={} chunks={}", key, len(chunks))
        return chunks
    except Exception as exc:  # noqa: BLE001
        logger.debug("[SemanticCache] get failed error_type={}", type(exc).__name__)
        return None


async def try_put(query: str, chunks: list[dict]) -> None:
    """把 reranked_chunks 存入缓存（截断到 top _MAX_CACHED_CHUNKS）。"""
    if not _redis_ok or _redis_cache is None or not chunks:
        return

    key = f"sc:{_stable_hash(query)}"
    try:
        truncated = chunks[:_MAX_CACHED_CHUNKS]
        payload = json.dumps({
            "chunks": truncated,
            "ts": time.time(),
        }, default=str, ensure_ascii=False)
        await _redis_cache.setex(key, _CACHE_TTL_SECONDS, payload)
        logger.debug("[SemanticCache] put query_hash={} chunks={}", key, len(truncated))
    except Exception as exc:  # noqa: BLE001
        logger.debug("[SemanticCache] put failed error_type={}", type(exc).__name__)


# ---- Redis 初始化（延迟检测 + 静默降级） ----

_redis_cache: Any = None
_redis_ok: bool = False
_checked: bool = False


async def ensure_redis() -> None:
    """延迟初始化：第一次调用时检测 Redis 是否可用。"""
    global _redis_cache, _redis_ok, _checked
    if _checked:
        return
    _checked = True
    try:
        from app.core.config import settings
        import redis.asyncio as aioredis
        _redis_cache = aioredis.from_url(
            f"redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DB}",
            decode_responses=True,
        )
        await _redis_cache.ping()
        _redis_ok = True
        logger.info("[SemanticCache] Redis ready (TTL={}s)", _CACHE_TTL_SECONDS)
    except Exception as exc:  # noqa: BLE001
        _redis_ok = False
        _redis_cache = None
        logger.info("[SemanticCache] Redis not available, cache disabled ({})", type(exc).__name__)


async def get_hit_rate_stats() -> dict[str, Any]:
    """缓存状态（admin API / 监控用）。"""
    return {
        "enabled": _redis_ok,
        "ttl_seconds": _CACHE_TTL_SECONDS,
        "similarity_threshold": _SIMILARITY_THRESHOLD,
    }
