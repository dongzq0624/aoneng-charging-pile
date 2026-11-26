"""重排序与相关性阈值校验节点。"""
from __future__ import annotations

from app.agent.state import AgentState
from app.core.config import settings
from app.rag.retrievers.bm25 import _tokens

# ---- Per-intent 动态阈值配置 ----
# 不同意图对检索精度要求不同：
#   quote          — 报价/价格查询：必须精确，阈值高
#   install_eval   — 安装评估：中间
#   knowledge_qa   — 通用知识问答：宽松，允许召回量换覆盖率
#   order_query    — 订单查询：订单号精确匹配通常 score 高，但模糊时不能太严
#   transfer       — 转人工：不需要检索，低阈值兜底
# SCORE_FLOOR = max(BASE, top_score × RATIO)
_INTENT_THRESHOLDS: dict[str, dict[str, float]] = {
    "quote":        {"threshold": 0.60, "floor_base": 0.35, "floor_ratio": 0.35},
    "install_eval": {"threshold": 0.50, "floor_base": 0.25, "floor_ratio": 0.30},
    "knowledge_qa": {"threshold": 0.40, "floor_base": 0.18, "floor_ratio": 0.25},
    "order_query":  {"threshold": 0.40, "floor_base": 0.15, "floor_ratio": 0.25},
    "transfer":     {"threshold": 0.20, "floor_base": 0.10, "floor_ratio": 0.20},
}
_DEFAULT_THRESHOLD = _INTENT_THRESHOLDS["knowledge_qa"]


def _resolve_thresholds(intent: str | None) -> dict[str, float]:
    if not intent:
        return _DEFAULT_THRESHOLD
    # 同时支持显式覆盖（sys_prompt / config 调优时可以 per-intent 配置）
    return _INTENT_THRESHOLDS.get(intent, _DEFAULT_THRESHOLD)


async def rerank_node(state: AgentState) -> AgentState:
    chunks = state.get("retrieved_chunks") or []
    intent = state.get("intent", "knowledge_qa")
    thresholds = _resolve_thresholds(intent)
    relevance_threshold = thresholds["threshold"]
    score_floor_base = thresholds["floor_base"]
    score_floor_ratio = thresholds["floor_ratio"]

    reranked = sorted(
        chunks,
        key=lambda c: c.get("rerank_score", c.get("score", 0)),
        reverse=True,
    )[:settings.RERANK_TOP_K]
    top_score = (
        reranked[0].get("rerank_score", reranked[0].get("score", 0)) if reranked else 0.0
    )
    if reranked and any("rerank_score" in chunk for chunk in reranked):
        passed = top_score >= relevance_threshold
        relevance_mode = "cross_encoder"
        # Cross-encoder 分数归一化 [0,1]，不相关 chunk 分数通常 <0.25，
        # 且低于 top_score 的 30%。用两者取大确保弱相关被过滤。
        score_floor = max(score_floor_base, top_score * score_floor_ratio)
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
        passed = coverage >= settings.RAG_MIN_QUERY_TERM_COVERAGE
        top_score = coverage
        relevance_mode = "term_coverage"
    trace = state.get("trace", [])
    trace.append(
        {
            "node": "rerank",
            "detail": {
                "intent": intent,
                "thresholds": thresholds,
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
