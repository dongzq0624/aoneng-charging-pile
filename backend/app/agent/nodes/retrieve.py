"""RAG 检索节点：调用检索管线（查询改写 → 混合检索 → 融合 → Rerank）。"""
from __future__ import annotations

from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)


async def retrieve_node(state: AgentState) -> AgentState:
    query = state.get("query") or ""
    chunks: list[dict] = []
    try:
        from app.rag.pipeline import retrieve

        chunks = await retrieve(query)
    except Exception as e:  # noqa: BLE001
        logger.warning("RAG 检索失败: {}", e)
        chunks = []
    trace = state.get("trace", [])
    trace.append({"node": "retrieve", "detail": {"chunks": len(chunks), "top_score": chunks[0]["score"] if chunks else 0}})
    return {"retrieved_chunks": chunks, "trace": trace}
