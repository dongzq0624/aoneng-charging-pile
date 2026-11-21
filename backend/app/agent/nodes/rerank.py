"""重排序与相关性阈值校验节点（方案 7.4 / 7.6）。"""
from __future__ import annotations

from app.agent.state import AgentState

RELEVANCE_THRESHOLD = 0.5  # 初始建议值，需用测试集标定


async def rerank_node(state: AgentState) -> AgentState:
    chunks = state.get("retrieved_chunks") or []
    reranked = sorted(chunks, key=lambda c: c.get("score", 0), reverse=True)[:5]
    top_score = reranked[0]["score"] if reranked else 0.0
    passed = top_score >= RELEVANCE_THRESHOLD
    trace = state.get("trace", [])
    trace.append({"node": "rerank", "detail": {"top_score": round(top_score, 4), "passed": passed, "kept": len(reranked)}})
    return {
        "reranked_chunks": reranked,
        "fused_chunks": reranked,
        "relevance_passed": passed,
        "trace": trace,
    }
