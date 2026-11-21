"""意图识别与路由节点（方案 6.2）。

骨架用规则分类；生产可接小模型/LLM 输出结构化意图 + 置信度。
"""
from __future__ import annotations

from app.agent.state import AgentState

# 关键词 → 意图
INTENT_RULES = [
    ("quote", ["报价", "多少钱", "价格", "费用", "预算"]),
    ("install_eval", ["安装", "能装吗", "电表", "车位", "物业"]),
    ("order_query", ["订单", "物流", "配送", "施工进度", "到哪了"]),
    ("transfer", ["转人工", "人工客服", "找真人"]),
    ("knowledge_qa", ["故障", "报错", "怎么", "为什么", "说明书", "参数", "区别"]),
]


async def intent_node(state: AgentState) -> AgentState:
    query = (state.get("query") or "").lower()
    intent, conf = "knowledge_qa", 0.5
    for it, keywords in INTENT_RULES:
        if any(k in query for k in keywords):
            intent, conf = it, 0.85
            break
    trace = state.get("trace", [])
    trace.append({"node": "intent", "detail": {"intent": intent, "confidence": conf}})
    return {"intent": intent, "intent_confidence": conf, "trace": trace}
