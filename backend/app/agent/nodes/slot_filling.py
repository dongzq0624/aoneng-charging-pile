"""槽位收集节点：报价/安装评估所需参数收集，缺参则反问（方案 6.2）。"""
from __future__ import annotations

from app.agent.state import AgentState

# 各意图所需槽位
REQUIRED_SLOTS = {
    "quote": ["product_model", "quantity"],
    "install_eval": [
        "meter_capacity_kw",
        "parking_type",
        "has_property_permit",
        "has_grounding",
    ],
}

SLOT_LABELS = {
    "product_model": "产品型号（例如 AEV-7K）",
    "quantity": "购买数量（台/套）",
    "meter_capacity_kw": "电表容量（kW）",
    "parking_type": "固定或租赁固定车位情况",
    "has_property_permit": "物业是否许可安装",
    "has_grounding": "是否具备可靠接地条件",
}


async def slot_filling_node(state: AgentState) -> AgentState:
    intent = state.get("intent")
    required = REQUIRED_SLOTS.get(intent, [])
    slots = state.get("slots") or {}
    missing = [s for s in required if s not in slots or slots[s] in (None, "")]
    complete = len(missing) == 0
    missing_slots = [name for name in missing]
    question = (
        "请补充以下信息：\n" + "\n".join(f"- {SLOT_LABELS.get(name, name)}" for name in missing)
        if missing
        else ""
    )
    trace = state.get("trace", [])
    trace.append({"node": "slot_filling", "detail": {"missing": missing, "complete": complete}})
    return {
        "slots": slots,
        "slots_complete": complete,
        "missing_slots": missing_slots,
        "clarifying_question": question,
        "trace": trace,
    }
