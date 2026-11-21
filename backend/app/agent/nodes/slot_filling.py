"""槽位收集节点：报价/安装评估所需参数收集，缺参则反问（方案 6.2）。"""
from __future__ import annotations

from app.agent.state import AgentState

# 各意图所需槽位
REQUIRED_SLOTS = {
    "quote": ["product_model", "quantity"],
    "install_eval": ["meter_capacity_kw", "parking_type"],
}


async def slot_filling_node(state: AgentState) -> AgentState:
    intent = state.get("intent")
    required = REQUIRED_SLOTS.get(intent, [])
    slots = state.get("slots") or {}
    missing = [s for s in required if s not in slots or slots[s] in (None, "")]
    complete = len(missing) == 0
    question = f"请补充以下信息：{'、'.join(missing)}" if missing else ""
    trace = state.get("trace", [])
    trace.append({"node": "slot_filling", "detail": {"missing": missing, "complete": complete}})
    return {
        "slots": slots,
        "slots_complete": complete,
        "clarifying_question": question,
        "trace": trace,
    }
