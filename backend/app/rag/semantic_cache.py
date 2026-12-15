"""Semantic Cache — 真语义相似度缓存（M5 2026-12-15）。

原理：query embedding → Milvus 语义集合 → 相似度 > 0.92 时直接返回缓存的 reranked_chunks。
原精确 hash 精确匹配已升级为语义相似度查找，换个问法问同一问题也能命中。

缓存结构：
- Redis key: sc:<query_hash> → JSON {"chunks": [...], "ts": float}
- Milvus 集合: aoneng_semantic_cache（query 归一化 hash + query embedding）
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
    """query → 稳定短 hash（Redis key + Milvus id 用）。"""
    import re
    normalized = re.sub(r"\s+", "", query.strip().lower())
    return hashlib.md5(normalized.encode()).hexdigest()[:12]


async def _milvus_available() -> bool:
    try:
        from app.core.milvus import get_milvus_client
        client = await get_milvus_client()
        return client is not None
    except Exception:
        return False


async def try_get(query: str) -> list[dict] | None:
    """尝试从缓存获取 reranked_chunks。

    M5 2026-12-15 升级：先走 Milvus 语义相似度查找（embedding + cosine similarity > 0.92），
    命中返回 chunks list；未命中或不可用时返回 None。
    """
    # ① 精确 hash 快速命中（相同 query 直接命中，最快路径）
    key = f"sc:{_stable_hash(query)}"
    try:
        from app.core.redis import redis_available, get_redis
        if await redis_available():
            data = await get_redis().get(key)
            if data:
                parsed = json.loads(data)
                if time.time() - parsed.get("ts", 0) < _CACHE_TTL_SECONDS:
                    chunks = parsed.get("chunks") or []
                    if chunks:
                        logger.info("[SemanticCache] exact hit hash={} chunks={}", key, len(chunks))
                        return chunks
    except Exception:  # noqa: BLE001
        pass

    # ② Milvus 语义相似度查找（换个问法的近似 query 命中）
    try:
        if await _milvus_available():
            from app.llm.embedding import embed_with_cache
            query_vec = await embed_with_cache(query)
            chunks = await _milvus_search_similar(query_vec)
            if chunks:
                logger.info("[SemanticCache] semantic hit hash={} chunks={}", key, len(chunks))
                # 回写 Redis（加快后续重复命中）
                await _put_redis(key, chunks)
                return chunks
    except Exception as exc:  # noqa: BLE001
        logger.warning("[SemanticCache] Milvus lookup failed error_type={}", type(exc).__name__)

    return None


async def _milvus_search_similar(query_vec: list[float]) -> list[dict] | None:
    """Milvus 语义相似度查找 — 找到相似度最高的且 > threshold 的缓存条目。"""
    try:
        from app.core.milvus import get_milvus_client
        client = await get_milvus_client()
        if client is None:
            return None

        # 搜索语义集合
        results = await client.search(
            collection_name="aoneng_semantic_cache",
            data=[query_vec],
            limit=5,
            output_fields=["chunks_json"],
        )
        if not results:
            return None
        # Milvus cosine 相似度：值越大越相似，取第一个
        hits = results[0] if isinstance(results, list) and results else []
        for hit in hits:
            score = hit.get("score", 0) or hit.get("distance", 0)
            # Milvus cosine 相似度 1.0 = 完全相同
            if score >= _SIMILARITY_THRESHOLD:
                chunk_json = hit.get("entity", {}).get("chunks_json") or hit.get("chunks_json")
                if chunk_json:
                    return json.loads(chunk_json)
        return None
    except Exception as exc:  # noqa: BLE001
        logger.warning("[SemanticCache] Milvus search failed: {}", exc)
        return None


async def _put_redis(key: str, chunks: list[dict]) -> None:
    try:
        from app.core.redis import redis_available, get_redis
        if not await redis_available():
            return
        payload = json.dumps({"chunks": chunks, "ts": time.time()}, default=str, ensure_ascii=False)
        await get_redis().setex(key, _CACHE_TTL_SECONDS, payload)
    except Exception:
        pass


async def try_put(query: str, chunks: list[dict]) -> None:
    """把 reranked_chunks 存入缓存（Redis hash + Milvus 向量）。

    M5 2026-12-15 升级：同时写 Redis（精确 hash 快路径）+ Milvus（embedding 相似度查找）。
    """
    if not chunks:
        return

    truncated = chunks[:_MAX_CACHED_CHUNKS]
    key = f"sc:{_stable_hash(query)}"

    # ① 写 Redis（精确 hash）
    await _put_redis(key, truncated)

    # ② 写 Milvus（embedding 向量）
    try:
        if await _milvus_available():
            from app.llm.embedding import embed_with_cache
            query_vec = await embed_with_cache(query)
            await _milvus_upsert(key, query_vec, truncated)
            logger.debug("[SemanticCache] Milvus upsert hash={}", key)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[SemanticCache] Milvus upsert failed error_type={}", type(exc).__name__)


async def _milvus_upsert(hash_id: str, query_vec: list[float], chunks: list[dict]) -> None:
    """向 Milvus 语义集合 upsert 一条缓存条目。"""
    try:
        from app.core.milvus import get_milvus_client
        client = await get_milvus_client()
        if client is None:
            return

        chunks_json = json.dumps(chunks, default=str, ensure_ascii=False)
        await client.upsert(
            collection_name="aoneng_semantic_cache",
            data=[{
                "id": hash_id,
                "vector": query_vec,
                "chunks_json": chunks_json,
                "ts": time.time(),
            }],
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("[SemanticCache] Milvus upsert failed: {}", exc)


async def ensure_redis() -> None:
    """兼容旧调用方（当前实现已在每次 try_get/try_put 中直接用 core.redis）。"""
    pass


async def get_hit_rate_stats() -> dict[str, Any]:
    """缓存状态（admin API / 监控用）。"""
    milvus_ok = False
    try:
        milvus_ok = await _milvus_available()
    except Exception:
        pass
    return {
        "enabled": True,
        "ttl_seconds": _CACHE_TTL_SECONDS,
        "similarity_threshold": _SIMILARITY_THRESHOLD,
        "milvus_semantic_search": milvus_ok,
        "mode": "semantic_v2",  # 标识已升级为真语义缓存
    }
