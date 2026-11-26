"""端到端检索编排：查询改写 → 向量召回 → BM25 召回 → RRF 融合 → Rerank → 聚父块。

检索失败或无结果时返回空列表，由上层给出无相关信息的回复。
Langfuse v5 tracing：retriever / generation 类型 observation 贯穿各阶段。
"""
from __future__ import annotations

import asyncio
import time
from contextlib import nullcontext

from app.core.logging import get_logger

logger = get_logger(__name__)


def _obs_ctx(as_type: str, name: str, **kw):
    """安全返回 Langfuse observation context，不可用时返回 nullcontext。"""
    try:
        from app.core.observability import observe

        return observe(name, as_type=as_type, **kw)
    except Exception:  # noqa: BLE001
        return nullcontext()


async def _timed_stage(name: str, operation):
    started_at = time.perf_counter()
    try:
        result = await operation()
    except Exception as exc:
        logger.warning(
            "RAG stage failed stage={} elapsed_ms={} error_type={}",
            name,
            round((time.perf_counter() - started_at) * 1000, 2),
            type(exc).__name__,
        )
        raise
    logger.info("RAG stage complete stage={} elapsed_ms={}", name, round((time.perf_counter() - started_at) * 1000, 2))
    return result


async def retrieve(query: str, top_k: int | None = None, session_id: str | None = None) -> list[dict]:
    """检索入口。session_id 用于 Langfuse tracing 关联。

    全部参数走 Settings（config.py），仅允许显式传入 top_k 覆盖默认（测试/特判场景）。
    """
    from app.core.config import settings

    eff_top_k = top_k if top_k is not None else settings.RERANK_TOP_K
    # 每路召回独立降级，只使用成功的真实候选；不生成或返回 mock 内容。
    try:
        from app.rag.query_rewrite import rewrite
        from app.rag.retrievers.bm25 import bm25_search
        from app.rag.retrievers.vector import vector_search
        from app.rag.fusion import rrf_fuse
        from app.rag.reranker import rerank

        # --- 查询改写 (observation type: span) ---
        try:
            with _obs_ctx(
                "span",
                "query_rewrite",
                input_val=query,
                metadata={"session_id": session_id},
            ) as obs:
                queries = await rewrite(query)
                try:
                    obs.update(output=queries)
                except Exception:  # noqa: BLE001
                    pass
        except Exception as exc:  # noqa: BLE001
            logger.warning("query rewrite failed; use original query error_type={}", type(exc).__name__)
            queries = [query]
        queries = [q.strip() for q in (queries or []) if isinstance(q, str) and q.strip()] or [query]
        queries = queries[:3]

        # --- variants 语义边界约束（P1 优化）---
        # LLM 改写可能引入原始 query 没有的概念。用 embedding Cosine 做边界过滤。
        if len(queries) > 1:
            try:
                from app.llm.embedding import embed
                import numpy as np

                orig_vec = np.array((await embed([query]))[0], dtype=np.float32)
                kept = [query]
                for v in queries[1:]:
                    v_vec = np.array((await embed([v]))[0], dtype=np.float32)
                    denom = float(np.linalg.norm(orig_vec) * np.linalg.norm(v_vec))
                    cosine = float(np.dot(orig_vec, v_vec) / denom) if denom > 0 else 0.0
                    if cosine >= 0.55:
                        kept.append(v)
                queries = kept[:3]
            except Exception as exc:  # noqa: BLE001
                logger.debug("query_rewrite cosine 过滤失败（跳过）: {}", type(exc).__name__)

        # --- 混合召回 (observation type: retriever) ---
        # P0 优化：Milvus 也跑全部 query_rewrite 变体（1+N 路向量检索，之前只跑 queries[0]）
        # 改写变体对"缩写→全称""品牌→厂家"类 query 有显著召回增益
        operations = []
        for expanded_query in queries:
            operations.append(("vector_search", lambda q=expanded_query: vector_search(q, top_k=settings.VECTOR_SEARCH_TOP_K)))
        for expanded_query in queries:
            operations.append(("bm25_search", lambda q=expanded_query: bm25_search(q, top_k=settings.BM25_SEARCH_TOP_K)))
        with _obs_ctx(
            "retriever",
            "hybrid_retrieval",
            input_val=queries,
            metadata={"session_id": session_id, "query_count": len(queries),
                      "vector_queries": len(queries), "bm25_queries": len(queries)},
        ) as obs:
            outcomes = await asyncio.gather(
                *(_timed_stage(name, operation) for name, operation in operations),
                return_exceptions=True,
            )
        ranked_lists: list[list[dict]] = []
        for (stage, _), outcome in zip(operations, outcomes):
            if isinstance(outcome, BaseException):
                logger.warning("{} unavailable error_type={}", stage, type(outcome).__name__)
            elif outcome:
                ranked_lists.append(outcome)
        if not ranked_lists:
            return []

        # --- RRF 融合（加权：Milvus 向量路权重 2.0，BM25 路 1.0）---
        fusion_started = time.perf_counter()
        # 显式按路数构造权重：前 N 路向量、后 N 路 BM25
        n_queries = len(queries)
        weights = ([settings.RRF_WEIGHT_MILVUS] * n_queries) + ([settings.RRF_WEIGHT_BM25] * n_queries)
        fused = rrf_fuse(
            *ranked_lists,
            k=settings.RRF_K,
            weights=weights,
        )
        logger.info(
            "RAG stage complete stage=fusion elapsed_ms={} candidates={}",
            round((time.perf_counter() - fusion_started) * 1000, 2),
            len(fused),
        )

        # --- Cross-Encoder 预筛选 ---
        prefiltered = fused[:settings.PRE_RERANK_TOP_K]
        if len(fused) > settings.PRE_RERANK_TOP_K:
            logger.info(
                "Cross-Encoder 预筛选 candidates={} → prefiltered={}",
                len(fused), len(prefiltered),
            )

        # --- Cross-Encoder 重排 (observation type: retriever) ---
        try:
            with _obs_ctx(
                "retriever",
                "cross_encoder_rerank",
                input_val=query,
                metadata={"candidate_count": len(prefiltered), "session_id": session_id},
            ) as obs:
                reranked = await rerank(query, prefiltered, top_k=eff_top_k)
                try:
                    obs.update(output={"chunk_count": len(reranked)})
                except Exception:  # noqa: BLE001
                    pass
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "reranking unavailable; preserve real fused candidates error_type={}",
                type(exc).__name__,
            )
            reranked = prefiltered[:eff_top_k]
        if reranked:
            return reranked
    except Exception as e:  # noqa: BLE001
        logger.warning("真实检索不可用 error_type={}", type(e).__name__)

    return []
