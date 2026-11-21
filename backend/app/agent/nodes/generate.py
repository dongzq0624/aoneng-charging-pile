"""回答合成节点：组织最终回复，强制带引用（方案 7.6）。

无引用 / 相关性不达标 → 拒答兜底。
"""
from __future__ import annotations

from app.agent.state import AgentState

REJECT_ANSWER = "抱歉，知识库中暂无相关信息，建议转人工坐席为您解答。"


async def generate_node(state: AgentState) -> AgentState:
    trace = state.get("trace", [])
    # 拒答分支
    if not state.get("relevance_passed", True):
        trace.append({"node": "generate", "detail": {"rejected": True, "reason": "相关性低于阈值"}})
        return {"answer": REJECT_ANSWER, "citations": [], "trace": trace}

    chunks = state.get("reranked_chunks") or []
    citations = [
        {"doc": c.get("doc", "未知文档"), "section": c.get("section", ""), "page": c.get("page", 0)}
        for c in chunks
    ]
    if not citations:
        trace.append({"node": "generate", "detail": {"rejected": True, "reason": "无引用来源"}})
        return {"answer": REJECT_ANSWER, "citations": [], "trace": trace}

    # 合成：骨架用模板；生产接 llm.client.chat(带引用上下文)
    ctx = "；".join(c.get("content", "")[:60] for c in chunks[:2])
    answer = f"根据知识库检索结果：{ctx}。以上信息供参考，具体以实际安装条件为准。"

    # 写操作未确认 → 不生成最终答案
    if state.get("needs_confirm") and not state.get("confirmed"):
        answer = "该操作需要您确认后才能执行，请确认。"

    trace.append({"node": "generate", "detail": {"citations": len(citations)}})
    return {"answer": answer, "citations": citations, "trace": trace}
