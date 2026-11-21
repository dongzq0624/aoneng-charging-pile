"""转人工节点：同步完整对话上下文给接手坐席（方案 4.4）。"""
from __future__ import annotations

from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)


async def transfer_node(state: AgentState) -> AgentState:
    session_id = state.get("session_id", "")
    reason = state.get("transfer_reason") or "用户主动转接 / 低置信度"
    # TODO: 推送会话上下文（历史 + trace + 检索片段）给在线坐席（Redis Pub/Sub 或 MQ）
    logger.info("转人工: session={} reason={}", session_id, reason)
    trace = state.get("trace", [])
    trace.append({"node": "transfer", "detail": {"reason": reason}})
    return {
        "transferred": True,
        "answer": f"已为您转接人工坐席（{reason}），请稍候。",
        "trace": trace,
    }
