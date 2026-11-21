"""人审确认节点：写操作工具（生成报价/创建工单）必须坐席确认后执行（HITL，方案 6.2）。"""
from __future__ import annotations

from app.agent.state import AgentState


async def human_confirm_node(state: AgentState) -> AgentState:
    needs = state.get("needs_confirm", False)
    # 骨架默认放行；生产环境应挂起执行，等待前端确认事件（LangGraph interrupt）
    confirmed = True if not needs else state.get("confirmed", False)
    trace = state.get("trace", [])
    trace.append({"node": "human_confirm", "detail": {"needs_confirm": needs, "confirmed": confirmed}})
    return {"confirmed": confirmed, "trace": trace}
