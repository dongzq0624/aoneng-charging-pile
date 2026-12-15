"""bge-large-zh Embedding 封装（方案 1.2，1024 维）。"""
from __future__ import annotations

import asyncio
import os
import threading
import time

# 国内访问 HuggingFace 默认走镜像，确保模型可下载（在加载 FlagEmbedding 前设置）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_model = None
_model_lock = threading.Lock()
_encode_semaphore = asyncio.Semaphore(settings.EMBEDDING_MAX_CONCURRENCY)
EMBEDDING_LOAD_TIMEOUT_SECONDS = 180.0  # bge-m3 2.2GB CPU 首次加载 ~68s，留足余量
EMBEDDING_ENCODE_TIMEOUT_SECONDS = settings.EMBEDDING_ENCODE_TIMEOUT_SECONDS


def _get_model():
    """加载/返回 FlagModel 单例（线程安全，供 asyncio.to_thread 调用）。"""
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from pathlib import Path

            from FlagEmbedding import FlagModel  # type: ignore

            # 优先本地模型目录（ModelScope 下载），不存在则回退到 HuggingFace repo id
            model_path = settings.EMBEDDING_MODEL
            local = Path(model_path)
            if not (local.exists() and (local / "config.json").exists()):
                model_path = settings.EMBEDDING_MODEL_HF
            _model = FlagModel(model_path, use_fp16=False)  # CPU 上 fp32 比 fp16 快
            logger.info("Embedding 模型已加载: {}", model_path)
        except Exception as e:  # noqa: BLE001
            logger.warning("Embedding 模型加载失败: {}", e)
    return _model


async def embed(texts: list[str]) -> list[list[float]]:
    """批量向量化。模型加载与 encode 均放到线程池，避免阻塞事件循环。"""
    started_at = time.perf_counter()
    try:
        model = await asyncio.wait_for(
            asyncio.to_thread(_get_model), timeout=EMBEDDING_LOAD_TIMEOUT_SECONDS
        )
    except TimeoutError as exc:
        logger.warning(
            "Embedding 模型加载超时 elapsed_ms={} timeout_seconds={}",
            round((time.perf_counter() - started_at) * 1000, 2),
            EMBEDDING_LOAD_TIMEOUT_SECONDS,
        )
        raise RuntimeError("Embedding 模型加载超时") from exc
    if model is None:
        raise RuntimeError("Embedding 模型不可用")
    await _encode_semaphore.acquire()
    encode_task = asyncio.create_task(asyncio.to_thread(lambda: model.encode(texts).tolist()))
    try:
        # Shield the worker thread: wait_for cancellation cannot stop native
        # inference, so keep the concurrency slot until the thread really exits.
        result = await asyncio.wait_for(
            asyncio.shield(encode_task), timeout=EMBEDDING_ENCODE_TIMEOUT_SECONDS
        )
    except BaseException as exc:
        if encode_task.done():
            _encode_semaphore.release()
        else:
            encode_task.add_done_callback(lambda _: _encode_semaphore.release())
        if not isinstance(exc, TimeoutError):
            raise
        logger.warning(
            "Embedding 向量化超时 timeout_seconds={}", EMBEDDING_ENCODE_TIMEOUT_SECONDS
        )
        raise RuntimeError("Embedding 向量化超时") from exc
    else:
        _encode_semaphore.release()
    logger.info("Embedding 完成 elapsed_ms={}", round((time.perf_counter() - started_at) * 1000, 2))
    return result


# ============================================================================
# ★ M6 2026-12-15：Query Embedding 本地缓存
# 归一化 query → Redis 存 embedding（JSON），TTL 30d；命中时跳过 CPU 推理。
# Redis 不可用时静默降级，直接走原生 embed（零开销）。
# ============================================================================

import hashlib as _hashlib
import json as _json

_QUERY_EMBED_TTL = 30 * 24 * 3600  # 30 天
_QUERY_EMBED_KEY_PREFIX = "aoneng:qembed:"
_QUERY_EMBED_CACHE_MAX_BYTES = 2 * 1024 * 1024  # 单条 embedding ≤ 2MB（1024 维 float32 ≈ 4KB，安全阈值）
_local_query_embed_cache: dict[str, list[float]] = {}  # 进程内兜底（Redis 不可用）
_local_query_embed_cache_max = 200  # LRU-like 简单上限


def _normalize_query(query: str) -> str:
    """归一化 query（去空白 + 小写），相同语义换个问法也能命中缓存。"""
    import re
    q = re.sub(r"\s+", "", query.strip().lower())
    return q


def _query_embed_key(query: str) -> str:
    return _QUERY_EMBED_KEY_PREFIX + _hashlib.md5(_normalize_query(query).encode()).hexdigest()


def _redis_get_async(key: str) -> str | None:
    """异步 Redis 读（静默降级：Redis 不可用 → None）。"""
    async def _do():
        try:
            from app.core.redis import redis_available, get_redis
            if not await redis_available():
                return None
            val = await get_redis().get(key)
            return val
        except Exception:  # noqa: BLE001
            return None
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # running loop 下不能 await，返回 None 触发本地缓存
            return None
    except Exception:
        pass
    try:
        return asyncio.run(_do())
    except Exception:
        return None


async def _redis_get(key: str) -> str | None:
    try:
        from app.core.redis import redis_available, get_redis
        if not await redis_available():
            return None
        return await get_redis().get(key)
    except Exception:  # noqa: BLE001
        return None


async def _redis_set(key: str, value: str, ttl: int) -> None:
    try:
        from app.core.redis import redis_available, get_redis
        if not await redis_available():
            return
        await get_redis().setex(key, ttl, value)
    except Exception:  # noqa: BLE001
        pass


async def embed_with_cache(query: str) -> list[float]:
    """query embedding with Redis cache (M6 2026-12-15).

    缓存策略：
    1. 归一化 query → MD5 → Redis key
    2. Redis 命中 → 直接反序列化返回（零推理开销）
    3. Redis 未命中 → 本地进程内 dict 命中 → 返回
    4. 均未命中 → 调原生 embed([query]) → 写 Redis + 写本地
    """
    norm = _normalize_query(query)
    redis_key = _query_embed_key(query)

    # ① Redis 命中
    cached = await _redis_get(redis_key)
    if cached:
        try:
            vec = _json.loads(cached)
            if isinstance(vec, list) and vec:
                # 回写本地（减少后续 Redis 调用）
                _local_query_embed_cache[norm] = vec
                return vec
        except Exception:
            pass

    # ② 本地命中
    if norm in _local_query_embed_cache:
        return _local_query_embed_cache[norm]

    # ③ 原生 embed
    vec = (await embed([query]))[0]

    # ④ 写 Redis（异步静默降级）
    try:
        payload = _json.dumps(vec)
        if len(payload.encode()) <= _QUERY_EMBED_CACHE_MAX_BYTES:
            await _redis_set(redis_key, payload, _QUERY_EMBED_TTL)
    except Exception:  # noqa: BLE001
        pass

    # ⑤ 写本地（LRU-like 上限）
    if len(_local_query_embed_cache) >= _local_query_embed_cache_max:
        # 随机淘汰一半（简单有效，避免 dict 变成无限增长的内存泄漏）
        import random
        keys = list(_local_query_embed_cache.keys())
        for k in random.sample(keys, _local_query_embed_cache_max // 2):
            del _local_query_embed_cache[k]
    _local_query_embed_cache[norm] = vec

    logger.debug("[QueryEmbedCache] miss → cache key={}", redis_key)
    return vec


def get_query_embed_cache_stats() -> dict:
    """缓存状态（admin API / 监控用）。"""
    return {
        "enabled": True,
        "ttl_seconds": _QUERY_EMBED_TTL,
        "local_cache_size": len(_local_query_embed_cache),
        "local_cache_max": _local_query_embed_cache_max,
    }
