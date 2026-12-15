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

# ★ 阿里云欠费熔断（2026-12-15）
# 阿里云百炼欠费后返回 HTTP 400 Arrearage，每次请求都重试 → 13s 本地 fallback。
# 用简单的 cooldown（进程内）熔断：检测到欠费 → 5 分钟内跳过阿里云直接用 fast path。
_aliyun_cooldown_until = 0.0  # time.time() 戳；0 表示无熔断
_aliyun_cooldown_lock = threading.Lock()
ALIYUN_COOLDOWN_SECONDS = 300  # 5 分钟 cooldown
ALIYUN_ARREARAGE_KEYWORDS = ("Arrearage", "overdue", "Access denied")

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
RERANKER_LOCAL_LOAD_TIMEOUT_SECONDS = 120.0  # bge-reranker-large 2.2GB CPU 首次加载 ~60s

def _get_local_model():
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from FlagEmbedding import FlagReranker  # type: ignore

            _model = FlagReranker(settings.RERANKER_MODEL, use_fp16=False)  # CPU 上 fp32 更快更稳定
            return _model
        except Exception as e:  # noqa: BLE001
            logger.warning("本地 reranker 模型加载失败: {} (type={})", e, type(e).__name__)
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

# --------------------------------------------------------------------------- #
# 本地 FlagReranker 早停路径（分批 rerank，够好就停）
# --------------------------------------------------------------------------- #

async def _local_rerank_with_early_stop(
    query: str,
    chunks: list[dict],
    top3_score_threshold: float = 0.75,
    min_pairs_before_check: int = 6,
    batch_size: int = 5,
) -> list[float]:
    """分批 rerank chunks：每批 5 个 pair，跑完排序看 top3 是否都够高（> threshold），
    够了就提前停（不再 rerank 剩余 chunks）。返回与 chunks 同序的 score 列表。

    实现：维护一个局部打分 dict（已跑过的 chunks 有分，未跑的临时放 0 分占位），
    每批结束后对所有 chunks 排序、检查 top3 分。
    """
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

    n = len(chunks)
    scores: list[float] = [0.0] * n  # 占位，每批填实值
    documents = [c.get("content", "") for c in chunks]

    # 分批 rerank
    total_batches = (n + batch_size - 1) // batch_size
    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(start + batch_size, n)
        batch_pairs = [[query, documents[i]] for i in range(start, end)]
        batch_scores = await asyncio.wait_for(
            asyncio.to_thread(model.compute_score, batch_pairs, normalize=True),
            timeout=RERANKER_SCORE_TIMEOUT_SECONDS,
        )
        if isinstance(batch_scores, (int, float)):
            batch_scores = [batch_scores]
        for j, s in enumerate(batch_scores):
            scores[start + j] = float(s)

        # 早停检查：至少跑 min_pairs 个 pair 再判断
        pairs_so_far = end  # 已填实值的数量
        if pairs_so_far >= min_pairs_before_check and pairs_so_far >= 3:
            # 只看已跑过的 pair（0 分占位不算）
            scored_pairs = [
                (i, scores[i]) for i in range(n) if scores[i] > 0.0 or i < end
            ]
            # 排序看 top3
            scored_pairs.sort(key=lambda x: x[1], reverse=True)
            top3 = scored_pairs[:3]
            if len(top3) >= 3 and all(s > top3_score_threshold for _, s in top3):
                logger.info(
                    "Reranker early-stop 触发: top3_scores={} pairs_done={} total={}",
                    [round(s, 3) for _, s in top3], pairs_so_far, n,
                )
                # 把剩余未跑的 pair 填 0 分（占位），保证 scores 长度对齐
                # 0 分会在最终排序中自然排后面
                break

    return scores

# --------------------------------------------------------------------------- #
# 统一入口
# ============================================================

async def rerank(
    query: str,
    chunks: list[dict],
    top_k: int | None = None,
    early_stop: bool = False,
) -> list[dict]:
    """对 chunks 做 cross-encoder 精排，保持稳定性：任何后端不可用时降级到原召回序。

    top_k 不传则走 settings.RERANK_TOP_K。
    early_stop=True 时：如果 top3 分数都 > RERANK_EARLY_STOP_TOP3_SCORE 且候选数 ≥ MIN_PAIRS，
    提前返回（主要影响本地 FlagReranker 分批路径；阿里云 API 一次性返回全量分数，
    早停语义等价于"排序后直接截断到 top_k"，不减少 API 调用量）。
    """
    if not chunks:
        return []

    eff_top_k = top_k if top_k is not None else settings.RERANK_TOP_K

    score_started_at = time.perf_counter()
    backend_used = "none"
    scores: list[float] | None = None
    actual_documents: list[str] | None = None

    # --- 早停参数读取（允许 override settings）---
    es_enabled = early_stop and settings.RERANK_EARLY_STOP_ENABLED
    es_top3 = settings.RERANK_EARLY_STOP_TOP3_SCORE
    es_min_pairs = settings.RERANK_EARLY_STOP_MIN_PAIRS

    # 1) 优先走阿里云百炼 —— 一次性返回全量分数
    if _use_aliyun() and time.time() >= _aliyun_cooldown_until:
        try:
            actual_documents = [c.get("content", "") for c in chunks]
            scores = await _aliyun_rerank(query, actual_documents)
            backend_used = "aliyun"
        except Exception as e:  # noqa: BLE001
            err_msg = str(e)
            # 欠费/账户问题 → 熔断 5 分钟，避免每次都重试浪费时间
            is_arrearage = any(kw.lower() in err_msg.lower() for kw in ALIYUN_ARREARAGE_KEYWORDS)
            if is_arrearage:
                global _aliyun_cooldown_until
                with _aliyun_cooldown_lock:
                    _aliyun_cooldown_until = time.time() + ALIYUN_COOLDOWN_SECONDS
                logger.warning(
                    "阿里云 rerank 账户异常（已熔断 {}s）: {}",
                    ALIYUN_COOLDOWN_SECONDS, err_msg[:200],
                )
            else:
                logger.warning("阿里云 rerank 失败，尝试本地模型: {}", err_msg[:200])

    # 2) 本地 FlagReranker 分批 rerank（支持早停）
    if scores is None:
        # 只要阿里云没拿到 scores（或根本没启用阿里云），就走本地。
        # 注意：阿里云失败时 backend_used 可能还是 "none"，不能用它来判断是否该走本地。
        try:
            if es_enabled and len(chunks) > es_min_pairs:
                # 分批 rerank，够好就停
                scores = await _local_rerank_with_early_stop(
                    query, chunks, es_top3, es_min_pairs
                )
            else:
                actual_documents = [c.get("content", "") for c in chunks]
                scores = await _local_rerank(query, actual_documents)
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
    # 如果分数超出 [0, 1] 范围，做 sigmoid 归一化，确保下游阈值语义统一。
    if scores and (max(scores) > 1.5 or min(scores) < -0.05):
        import math as _math
        scores = [1.0 / (1.0 + _math.exp(-s)) for s in scores]
        logger.info("Reranker 分数 sigmoid 归一化（原范围超 [0,1]，疑似 logits）")

    # 5) 写回分数、排序
    logger.info(
        "Reranker 打分完成 backend={} elapsed_ms={} candidates={} early_stop={}",
        backend_used,
        round((time.perf_counter() - score_started_at) * 1000, 2),
        len(chunks),
        es_enabled,
    )
    for c, s in zip(chunks, scores):
        c["retrieval_score"] = c.get("score")
        c["rerank_score"] = float(s)
        c["score"] = float(s)
    chunks.sort(key=lambda x: x["score"], reverse=True)
    return chunks[:eff_top_k]

async def warmup() -> None:
    """预热：百炼模式初始化 httpx 客户端；同时后台预加载本地模型（双保险）。"""
    if _use_aliyun():
        client = _get_aliyun_client()
        logger.info("Reranker 预热完成(阿里云) backend_ok={}", client is not None)
    # 无论百炼与否，都后台预加载本地模型（百炼挂时 0 切换延迟）
    global _model_load_task
    if _model is None and (_model_load_task is None or _model_load_task.done()):
        _model_load_task = asyncio.create_task(asyncio.to_thread(_get_local_model))
        logger.info("Reranker 后台预加载本地模型...")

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
