"""ClarifyAgent — 槽位缺失追问。

职责：把 InstallAgent 产出的 missing_slots 转成自然语言追问，
emit artifact(type=clarify) 让前端渲染追问框。

输入（只读）：state.missing_slots
输出（只写）：state.artifact(type=clarify) / answer

禁止：自己判断缺什么槽位（InstallAgent 已产出 missing_slots）。
"""
from __future__ import annotations

import time
from typing import Any

from app.agent.agents import SubAgent
from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)


_SLOT_LABELS: dict[str, str] = {
    "transformer_kva": "变压器容量（kVA）",
    "parking_spots": "车位数量",
    "Pother": "固定负荷（kW）",
    "device_power_kw": "桩功率（kW）",
    "parallel_count": "设备台数",
    "scenario": "应用场景",
    "transformer_type": "变压器类型",
}


class ClarifyAgent(SubAgent):
    name = "clarify"
    description = "槽位缺失追问"

    def tool_names(self) -> list[str]:
        return []

    async def run(self, state: AgentState) -> dict[str, Any]:
        agent_t0 = time.perf_counter()
        missing = state.get("missing_slots") or []
        intent = state.get("intent", "knowledge_qa")
        answer = self._build_clarify_text(missing)

        artifact = {
            "type": "clarify",
            "missing_slots": missing,
            "question": answer,
        }

        logger.info("[clarify] missing={}", missing)

        return {
            "artifact": artifact,
            "answer": answer,
            "trace": [{"node": "clarify_agent.text_gen", "detail": {
                "missing": missing, "missing_count": len(missing), "intent": intent,
                "duration_ms": round((time.perf_counter() - agent_t0) * 1000, 2),
            }}],
            "history": [{"role": "assistant", "content": answer}],
        }

    def _build_clarify_text(self, missing: list[str]) -> str:
        if not missing:
            return "能再描述一下您的需求吗？"
        labels = [_SLOT_LABELS.get(k, k) for k in missing]
        return f"为了准确评估，还需要补充：{'、'.join(labels)}。"
