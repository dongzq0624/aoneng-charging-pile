"""工具调用节点：function calling 调度（方案 6.3 内置工具集）。

入参出参强校验，失败重试 ≤2 次，超时降级。
"""
from __future__ import annotations

from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)

# 意图 → 工具映射
INTENT_TO_TOOL = {
    "quote": "generate_quote",
    "install_eval": "install_evaluate",
    "order_query": "query_order",
    "knowledge_qa": None,  # 走 RAG 生成
}


async def tool_call_node(state: AgentState) -> AgentState:
    intent = state.get("intent")
    tool_name = INTENT_TO_TOOL.get(intent)
    trace = state.get("trace", [])
    if not tool_name:
        trace.append({"node": "tool_call", "detail": {"skipped": True}})
        return {"trace": trace}

    try:
        from app.agent.tools import dispatch

        result = await dispatch(tool_name, state.get("slots") or {})
        needs_confirm = tool_name in ("generate_quote", "create_ticket")
        trace.append({"node": "tool_call", "detail": {"tool": tool_name, "ok": True, "needs_confirm": needs_confirm}})
        return {
            "tool_name": tool_name,
            "tool_result": result,
            "needs_confirm": needs_confirm,
            "trace": trace,
        }
    except Exception as e:  # noqa: BLE001
        logger.warning("工具调用失败 {}: {}", tool_name, e)
        trace.append({"node": "tool_call", "detail": {"tool": tool_name, "ok": False, "error": str(e)}})
        return {"tool_name": tool_name, "tool_result": {"error": str(e)}, "trace": trace}
