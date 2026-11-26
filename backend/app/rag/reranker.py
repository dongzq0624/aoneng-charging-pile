"""重排序封装：阿里云百炼 rerank API（主）+ 本地 bge-reranker-large（兜底）双后端。

与 Embedding 统一策略：RERANKER_PROVIDER=auto 时，配置了 DASHSCOPE_API_KEY 走 API；
否则回退本地模型。对外接口 rerank(query, chunks, top_k) -> list[dict] 保持不变。
"""
from __future__ import annotations

import asyncio
import math
import threading
import time
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

RERANKER_SCORE_TIMEOUT_SECONDS = 15.0

# ============================================================
# 后端选择
# ============================================================

def _use_aliyun() -> bool:
    prov = (settings.RERANKER_PROVIDER or "auto").lower()
    if prov == "aliyun":
        return True
    if prov == "local":
        return False
    return bool(settings.DASHSCOPE_API_KEY)


# ============================================================
# 阿里云百炼 rerank HTTP API
# ============================================================

_ALIYUN_RERANK_URL = "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank"
_aliyun_client: Optional[object] = None
_aliyun_client_lock = threading.Lock()


def _get_aliyun_client():
    global _aliyun_client
    if _aliyun_client is not None:
        return _aliyun_client
    with _aliyun_client_lock:
        if _aliyun_client is not None:
            return _aliyun_client
        try:
            import httpx

            _aliyun_client = httpx.AsyncClient(
                timeout=RERANKER_SCORE_TIMEOUT_SECONDS,
            )
        except Exception as e:  # noqa: BLE001
            logger.debug("阿里云 rerank httpx 客户端初始化失败: {}", e)
    return _aliyun_client


async def _aliyun_rerank(query: str, documents: list[str]) -> list[float]:
    """调用阿里云百炼 qwen3.7-text-rerank。返回与 documents 同序的 relevance_score。"""
    import httpx

    client = _get_aliyun_client()
    if client is None:
        raise RuntimeError("阿里云 rerank 客户端不可用")

    payload = {
        "model": settings.ALIYUN_RERANK_MODEL,
        "input": {
            "query": query,
            "documents": documents,
        },
        "parameters": {
            "top_n": len(documents),
            "return_documents": False,
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.DASHSCOPE_API_KEY}",
        "Content-Type": "application/json",
    }
    resp = await asyncio.wait_for(
        client.post(_ALIYUN_RERANK_URL, json=payload, headers=headers),
        timeout=RERANKER_SCORE_TIMEOUT_SECONDS,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"阿里云 rerank HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    results = data.get("output", {}).get("results", [])
    if not results:
        raise RuntimeError(f"阿里云 rerank 无结果: {data}")
    # results 按 relevance_score 从高到低排序，每个有 index
    score_map: dict[int, float] = {}
    for r in results:
        idx = int(r.get("index", -1))
        score = float(r.get("relevance_score", 0.0))
        if idx >= 0:
            score_map[idx] = score
    # 回补缺失索引（给 0 分）
    return [score_map.get(i, 0.0) for i in range(len(documents))]


# ============================================================
# 本地 FlagReranker（兜底）
# ============================================================

_model = None
_model_lock = threading.Lock()
_model_load_task: asyncio.Task | None = None
RERANKER_LOCAL_LOAD_TIMEOUT_SECONDS = 30.0


def _get_local_model():
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from FlagEmbedding import FlagReranker  # type: ignore

            _model = FlagReranker(settings.RERANKER_MODEL, use_fp16=True)
            return _model
        except Exception as e:  # noqa: BLE001
            logger.debug("本地 reranker 模型未加载: {}", e)
            return None


async def _local_rerank(query: str, documents: list[str]) -> list[float]:
    global _model_load_task
    if _model is None:
        if _model_load_task is None or _model_load_task.done():
            _model_load_task = asyncio.create_task(asyncio.to_thread(_get_local_model))
        try:
            model = await asyncio.wait_for(
                asyncio.shield(_model_load_task),
                timeout=RERANKER_LOCAL_LOAD_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            raise RuntimeError("本地 reranker 模型加载超时")
    else:
        model = _model
    if model is None:
        raise RuntimeError("本地 reranker 模型不可用")
    pairs = [[query, d] for d in documents]
    scores = await asyncio.wait_for(
        asyncio.to_thread(model.compute_score, pairs, normalize=True),
        timeout=RERANKER_SCORE_TIMEOUT_SECONDS,
    )
    if isinstance(scores, (int, float)):
        scores = [scores]
    return [float(s) for s in scores]


# ============================================================
# 统一入口
# ============================================================

async def rerank(query: str, chunks: list[dict], top_k: int | None = None) -> list[dict]:
    """对 chunks 做 cross-encoder 精排，保持稳定性：任何后端不可用时降级到原召回序。

    top_k 不传则走 settings.RERANK_TOP_K。
    """
    if not chunks:
        return []

    eff_top_k = top_k if top_k is not None else settings.RERANK_TOP_K

    score_started_at = time.perf_counter()
    documents = [c.get("content", "") for c in chunks]
    backend_used = "none"
    scores: list[float] | None = None

    # 1) 优先走阿里云百炼
    if _use_aliyun():
        try:
            scores = await _aliyun_rerank(query, documents)
            backend_used = "aliyun"
        except Exception as e:  # noqa: BLE001
            logger.warning("阿里云 rerank 失败，尝试本地模型: {}", e)

    # 2) 降级本地模型（仅当后端是 auto 或 local 时）
    if scores is None and (not _use_aliyun() or backend_used == "aliyun"):
        try:
            scores = await _local_rerank(query, documents)
            backend_used = "local"
        except Exception as e:  # noqa: BLE001
            logger.warning("本地 reranker 不可用，沿用原召回顺序: {}", e)

    # 3) 双后端都不可用 → 原顺序降级
    if scores is None or len(scores) != len(chunks) or any(
        not math.isfinite(s) for s in scores
    ):
        logger.info("Reranker 双后端均不可用，使用原召回顺序 candidates={}", len(chunks))
        return chunks[:eff_top_k]

    # 4) 分数归一化（防御性）：阿里云 sigmoid 已是 0-1，本地 bge 可能返回 logits（-10~20）。
    #    如果分数超出 [0, 1] 范围，做 sigmoid 归一化，确保下游阈值语义统一。
    if scores and (max(scores) > 1.5 or min(scores) < -0.05):
        import math as _math
        scores = [1.0 / (1.0 + _math.exp(-s)) for s in scores]
        logger.info("Reranker 分数 sigmoid 归一化（原范围超 [0,1]，疑似 logits）")

    # 5) 写回分数、排序
    logger.info(
        "Reranker 打分完成 backend={} elapsed_ms={} candidates={}",
        backend_used,
        round((time.perf_counter() - score_started_at) * 1000, 2),
        len(chunks),
    )
    for c, s in zip(chunks, scores):
        c["retrieval_score"] = c.get("score")
        c["rerank_score"] = float(s)
        c["score"] = float(s)
    chunks.sort(key=lambda x: x["score"], reverse=True)
    return chunks[:eff_top_k]


async def warmup() -> None:
    """预热：阿里云模式仅初始化 httpx 客户端；本地模式后台加载模型。"""
    if _use_aliyun():
        client = _get_aliyun_client()
        logger.info("Reranker 预热完成(阿里云) backend_ok={}", client is not None)
        return
    # 本地后台加载（不阻塞启动）
    global _model_load_task
    if _model is None and (_model_load_task is None or _model_load_task.done()):
        _model_load_task = asyncio.create_task(asyncio.to_thread(_get_local_model))


async def close_client() -> None:
    """关闭 httpx 客户端连接池。"""
    global _aliyun_client
    client, _aliyun_client = _aliyun_client, None
    if client is None:
        return
    try:
        await client.aclose()
    except Exception as e:  # noqa: BLE001
        logger.debug("关闭阿里云 rerank 客户端失败: {}", e)
