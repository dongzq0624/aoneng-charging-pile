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


async def retrieve(
    query: str,
    top_k: int | None = None,
    session_id: str | None = None,
    allowed_doc_ids: list[int] | None = None,
    fast_mode: bool = False,
) -> list[dict]:
    """检索入口。session_id 用于 Langfuse tracing 关联。
    allowed_doc_ids 为知识库目录级 RBAC 过滤白名单（None = 不做权限过滤，兼容测试/管理后台）。
    fast_mode=True 跳过 query rewrite + Cross-Encoder rerank + Langfuse tracing，
    仅跑原始 query → hybrid retrieval → RRF 融合，用于离线评测场景（50 条并行可在 10s 内完成）。
    """
    from app.core.config import settings

    eff_top_k = top_k if top_k is not None else settings.RERANK_TOP_K
    # 每路召回独立降级，只使用成功的真实候选；不生成或返回 mock 内容。
    try:
        from app.rag.retrievers.bm25 import bm25_search
        from app.rag.retrievers.vector import vector_search
        from app.rag.fusion import rrf_fuse

        if fast_mode:
            # ============ FAST PATH ：只跑 hybrid retrieval + RRF ============
            # Recall@K 衡量"正确文档是否被召回"，Cross-Encoder rerank 只是重排序不增加召回，
            # query rewrite 对召回影响也很小。eval 场景跳过这两步可将单条耗时从 2-3s 降到 200ms。
            queries = [query]
            _obs = nullcontext()
        else:
            # ============ FULL PATH ============
            from app.rag.query_rewrite import rewrite
            from app.rag.reranker import rerank
            _obs = None  # 走完整 observation 链路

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
            operations.append(("vector_search", lambda q=expanded_query: vector_search(q, top_k=settings.VECTOR_SEARCH_TOP_K, doc_ids=allowed_doc_ids)))
        for expanded_query in queries:
            operations.append(("bm25_search", lambda q=expanded_query: bm25_search(q, top_k=settings.BM25_SEARCH_TOP_K, doc_ids=allowed_doc_ids)))
        with (_obs_ctx(
            "retriever",
            "hybrid_retrieval",
            input_val=queries,
            metadata={"session_id": session_id, "query_count": len(queries),
                      "vector_queries": len(queries), "bm25_queries": len(queries)},
        ) if not fast_mode else nullcontext()):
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

        # --- RBAC 兜底白名单过滤（defense-in-depth）---
        # 即使底层 vector_search/bm25_search 已加 doc_ids filter，
        # 这里再筛一次融合结果，确保不会有越权文档混入。
        if allowed_doc_ids:
            allowed_set = set(allowed_doc_ids)
            prefiltered = [c for c in prefiltered if c.get("doc_id") in allowed_set]
            logger.info(
                "RAG RBAC filter applied candidates={} → after_filter={} doc_ids_count={}",
                len(fused), len(prefiltered), len(allowed_doc_ids),
            )

        if len(fused) > settings.PRE_RERANK_TOP_K:
            logger.info(
                "Cross-Encoder 预筛选 candidates={} → prefiltered={}",
                len(fused), len(prefiltered),
            )

        if fast_mode:
            # --- FAST PATH ：跳过 Cross-Encoder rerank ---
            # Recall@K 只关心"正确文档是否被召回"，不关心排序位置，
            # Cross-Encoder rerank 只是重排序不增加召回。
            reranked = prefiltered[:eff_top_k]
        else:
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

    # --- P1-1：空结果模糊匹配降级 ---
    # 主路径完全无召回时，单独跑一次 BM25 top 1，找可能没入 RRF 的模糊候选。
    # 命中则带 degraded=True 标记返回，供 generate 节点在 prompt 里提示用户。
    try:
        from app.rag.retrievers.bm25 import bm25_search as _bm25
        fuzzy = await _bm25(query, top_k=1, doc_ids=allowed_doc_ids)
        if fuzzy:
            f0 = fuzzy[0]
            f0["degraded"] = True
            f0["degrade_reason"] = "fuzzy_bm25_fallback"
            logger.info(
                "RAG empty-result fuzzy fallback hit doc_id={} score={}",
                f0.get("doc_id"), f0.get("score"),
            )
            return fuzzy
    except Exception:  # noqa: BLE001
        logger.debug("Fuzzy fallback failed silently")

    return []
