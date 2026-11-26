"""重排序与相关性阈值校验节点。"""
from __future__ import annotations

from app.agent.state import AgentState
from app.core.config import settings
from app.rag.retrievers.bm25 import _tokens

RELEVANCE_THRESHOLD = settings.RAG_RELEVANCE_THRESHOLD
MIN_QUERY_TERM_COVERAGE = settings.RAG_MIN_QUERY_TERM_COVERAGE


async def rerank_node(state: AgentState) -> AgentState:
    chunks = state.get("retrieved_chunks") or []
    reranked = sorted(
        chunks,
        key=lambda c: c.get("rerank_score", c.get("score", 0)),
        reverse=True,
    )[:settings.RERANK_TOP_K]
    top_score = (
        reranked[0].get("rerank_score", reranked[0].get("score", 0)) if reranked else 0.0
    )
    if reranked and any("rerank_score" in chunk for chunk in reranked):
        passed = top_score >= RELEVANCE_THRESHOLD
        relevance_mode = "cross_encoder"
        # Cross-encoder 分数归一化 [0,1]，不相关 chunk 分数通常 <0.25，
        # 且低于 top_score 的 30%。用两者取大确保弱相关被过滤。
        score_floor = max(settings.SCORE_FLOOR_BASE, top_score * settings.SCORE_FLOOR_RATIO)
        filtered = [c for c in reranked if c.get("rerank_score", 0) >= score_floor]
        if filtered:
            reranked = filtered
        # 保底：如果全被过滤（意味着检索质量差），保留 top1 避免空结果
    else:
        try:
            from app.rag.query_rewrite import rewrite

            query_variants = await rewrite(state.get("query", ""))
        except Exception:  # noqa: BLE001
            query_variants = [state.get("query", "")]
        query_term_sets = [set(_tokens(query)) for query in query_variants if query]
        if not query_term_sets:
            query_term_sets = [set(_tokens(state.get("query", "")))]
        coverage = max(
            (
                len(query_terms & set(_tokens(chunk.get("content", ""))))
                / max(1, len(query_terms))
                for chunk in reranked
                for query_terms in query_term_sets
            ),
            default=0.0,
        )
        passed = coverage >= MIN_QUERY_TERM_COVERAGE
        top_score = coverage
        relevance_mode = "term_coverage"
    trace = state.get("trace", [])
    trace.append(
        {
            "node": "rerank",
            "detail": {
                "top_score": round(float(top_score), 4),
                "passed": passed,
                "kept": len(reranked),
                "mode": relevance_mode,
            },
        }
    )
    return {
        "reranked_chunks": reranked,
        "fused_chunks": reranked,
        "relevance_passed": passed,
        "trace": trace,
    }
