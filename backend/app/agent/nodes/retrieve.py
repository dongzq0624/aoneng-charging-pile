"""RAG 检索节点：调用检索管线（查询改写 → 混合检索 → 融合 → Rerank）。"""
from __future__ import annotations

import asyncio

from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)
RAG_RETRIEVAL_TIMEOUT_SECONDS = 45.0


async def retrieve_node(state: AgentState) -> AgentState:
    query = state.get("query") or ""
    session_id = state.get("session_id")
    chunks: list[dict] = []
    try:
        from app.rag.pipeline import retrieve

        chunks = await asyncio.wait_for(
            retrieve(query, session_id=session_id), timeout=RAG_RETRIEVAL_TIMEOUT_SECONDS
        )
    except TimeoutError:
        logger.warning(
            "RAG 检索超时 timeout_seconds={}，本轮无检索结果",
            RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("RAG 检索失败 error_type={}", type(e).__name__)
        chunks = []
    trace = state.get("trace", [])
    trace.append({"node": "retrieve", "detail": {"chunks": len(chunks), "top_score": chunks[0]["score"] if chunks else 0}})
    return {"retrieved_chunks": chunks, "trace": trace}
