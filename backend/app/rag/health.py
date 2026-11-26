"""RAG 自动健康检查（P2）。

每小时跑一次：Milvus/ES/Redis 连接 + 预热 query 跑 pipeline.retrieve，
结果存 Redis key `rag:health:last`（TTL 2h），供 /api/rag-observability/health 读取。
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)

REDIS_KEY = "rag:health:last"
INTERVAL_SECONDS = 3600  # 每小时一次
PREHEAT_QUERIES = ["SOH 是什么？", "PCS 有哪些品牌？"]


async def run_once() -> dict[str, Any]:
    """跑一次完整健康检查，返回结果 dict。"""
    started = time.time()
    result: dict[str, Any] = {
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": "ok",
        "checks": {},
    }

    # 1. Redis ping
    try:
        from app.core.redis import get_redis
        r = get_redis()
        pong = await r.ping()
        result["checks"]["redis"] = {"ok": bool(pong)}
    except Exception as e:  # noqa: BLE001
        result["checks"]["redis"] = {"ok": False, "error": str(e)}
        result["status"] = "degraded"

    # 2. Milvus
    try:
        from app.core.milvus import get_client
        from app.core.config import settings

        mv = get_client()
        stats = await mv.describe_collection(settings.MILVUS_COLLECTION)
        row_count = int(stats.get("row_count", 0))
        result["checks"]["milvus"] = {
            "ok": True,
            "collection": settings.MILVUS_COLLECTION,
            "row_count": row_count,
        }
    except Exception as e:  # noqa: BLE001
        result["checks"]["milvus"] = {"ok": False, "error": str(e)}
        result["status"] = "degraded"

    # 3. ES ping
    try:
        from app.core.es import get_client

        es = get_client()
        info = await es.info()
        health = info.get("version", {}).get("number", "unknown")
        result["checks"]["elasticsearch"] = {"ok": True, "version": health}
    except Exception as e:  # noqa: BLE001
        result["checks"]["elasticsearch"] = {"ok": False, "error": str(e)}
        result["status"] = "degraded"

    # 4. 预热 query → pipeline.retrieve
    try:
        from app.rag.pipeline import retrieve

        for q in PREHEAT_QUERIES[:2]:
            chunks = await retrieve(q, top_k=5)
            top_score = chunks[0].score if chunks else 0.0
            result["checks"][f"retrieve:{q}"] = {
                "ok": top_score >= 0.5,
                "chunks": len(chunks),
                "top_score": round(top_score, 4),
            }
            if top_score < 0.5:
                result["status"] = "degraded"
    except Exception as e:  # noqa: BLE001
        result["checks"]["retrieve"] = {"ok": False, "error": str(e)}
        result["status"] = "degraded"

    result["elapsed_s"] = round(time.time() - started, 2)
    return result


async def run_and_cache() -> dict[str, Any]:
    """跑一次并缓存到 Redis。"""
    try:
        data = await run_once()
    except Exception as e:  # noqa: BLE001
        data = {
            "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": "error",
            "error": str(e),
            "checks": {},
        }

    try:
        from app.core.redis import get_redis

        r = get_redis()
        await r.set(REDIS_KEY, json.dumps(data, ensure_ascii=False), ex=7200)
    except Exception as e:  # noqa: BLE001
        logger.debug("健康检查结果写入 Redis 失败: {}", e)

    logger.info(
        "RAG 健康检查完成 status={} elapsed={}s", data.get("status"), data.get("elapsed_s")
    )
    return data


async def read_cached() -> dict[str, Any] | None:
    """读 Redis 缓存（可能为空）。"""
    try:
        from app.core.redis import get_redis

        r = get_redis()
        raw = await r.get(REDIS_KEY)
        if not raw:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)
    except Exception as e:  # noqa: BLE001
        logger.debug("健康检查结果读取 Redis 失败: {}", e)
        return None


async def loop() -> None:
    """后台循环：每隔 INTERVAL_SECONDS 秒跑一次。"""
    logger.info("RAG 健康检查后台循环启动 interval={}s", INTERVAL_SECONDS)
    # 启动后先等 60s（等其他后台协程就绪）
    await asyncio.sleep(60)
    while True:
        try:
            await run_and_cache()
        except Exception as e:  # noqa: BLE001
            logger.exception("健康检查循环异常: {}", e)
        await asyncio.sleep(INTERVAL_SECONDS)
