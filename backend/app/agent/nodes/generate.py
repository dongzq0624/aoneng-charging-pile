"""回答合成节点：组织最终回复，强制带引用（方案 7.6）。

v2 升级（2026-11-25）：模板从 PromptManager 获取（Redis 缓存 → DB → BUILTIN 兜底）。
"""
from __future__ import annotations

from typing import AsyncIterator

from app.agent.state import AgentState
from app.llm.prompts.default import (
    DEFAULT_TEMPLATE_KEY,
    INTENT_TEMPLATE_MAP,
)

REJECT_ANSWER = "知识库暂无此信息。"


def _select_template_key(state: AgentState) -> str:
    """根据 AgentState.intent 选模板 key，找不到时兜底 knowledge_qa。"""
    intent = (state.get("intent") or DEFAULT_TEMPLATE_KEY).strip()
    return INTENT_TEMPLATE_MAP.get(intent, DEFAULT_TEMPLATE_KEY)


async def _fetch_template(template_key: str, db=None) -> str:
    """从 PromptManager 获取模板内容。DB 为空时走 BUILTIN 兜底（无缓存）。"""
    if db is not None:
        from app.llm.prompt_manager import get_prompt
        return await get_prompt(template_key, db=db)
    from app.llm.prompts.default import BUILTIN_PROMPTS
    return BUILTIN_PROMPTS.get(template_key, "")


async def prepare_generation(state: AgentState, db=None) -> dict:
    from app.core.config import settings

    trace = state.get("trace", [])
    chunks = state.get("reranked_chunks") or []
    has_degraded = any(c.get("degraded") for c in chunks)

    # 拒答分支（但 degraded 模糊降级结果不走拒答）
    if not state.get("relevance_passed", True) and not has_degraded:
        trace.append({"node": "generate", "detail": {"rejected": True, "reason": "相关性低于阈值"}})
        return {"answer": REJECT_ANSWER, "citations": [], "trace": trace}

    template_key = _select_template_key(state)
    trace.append(
        {
            "node": "generate",
            "detail": {
                "intent": state.get("intent"),
                "intent_confidence": state.get("intent_confidence"),
                "template_key": template_key,
                "degraded_fallback": has_degraded,
            },
        }
    )

    chunks = state.get("reranked_chunks") or []
    # citations 只保留高置信 chunk（rerank_score ≥ 0.70 或 rerank_score ≥ top1×0.75），
    # 且按 doc 聚合取每个 doc 的最高分 chunk（最多 3 个最相关 doc）。
    # 避免 Cross-encoder 给"时间""停车费"这类通用关键词误召回画册/百问，
    # 导致引用来源混入无关文档（LLM 回答实际只入职指引内容）。
    MIN_CITATION_SCORE = 0.70
    top1_score = (
        chunks[0].get("rerank_score", chunks[0].get("score", 0)) if chunks else 0.0
    )
    doc_best: dict[str, tuple[float, dict]] = {}  # doc_name → (best_score, chunk)
    for c in chunks:
        score = c.get("rerank_score", c.get("score", 0)) or 0.0
        # 绝对阈值 0.70 或 相对 top1 的 75%（两者取小，兜底）
        threshold = min(MIN_CITATION_SCORE, top1_score * 0.75) if top1_score > 0 else MIN_CITATION_SCORE
        if score < threshold:
            continue
        doc_name = c.get("doc") or "未知文档"
        if doc_name not in doc_best or score > doc_best[doc_name][0]:
            doc_best[doc_name] = (score, c)

    # 按最高分排序，最多保留 3 个最相关 doc
    citations_sorted = sorted(doc_best.values(), key=lambda x: x[0], reverse=True)[:3]
    citations = [
        {
            "doc": c.get("doc", "未知文档"),
            "section": c.get("section", ""),
            "page": c.get("page", 0),
        }
        for _, c in citations_sorted
    ]
    # 如果过滤后为空（极端：所有 chunk 分数都低），兜底保留 chunks[:2]
    if not citations:
        citations = [
            {
                "doc": c.get("doc", "未知文档"),
                "section": c.get("section", ""),
                "page": c.get("page", 0),
            }
            for c in chunks[:2]
        ]
    # 转人工等场景不需要检索片段
    if template_key == "transfer_handoff":
        citations = []

    degraded_prefix = ""
    if has_degraded:
        degraded_prefix = (
            "【注意】以下检索片段为模糊匹配结果，可能不完全准确。"
            "请在回答开头用一段话提示用户：以下为模糊检索结果，仅供参考。"
            "如果片段内容不足以准确回答问题，建议建议用户提供更多细节或转人工。\n\n"
        )
    context = degraded_prefix + "\n\n".join(
        f"来源：{c.get('doc', '未知文档')} / {c.get('section', '')}\n{c.get('content', '')}"
        for c in chunks[:settings.RERANK_TOP_K]
    )[:settings.CONTEXT_MAX_CHARS]
    template_content = await _fetch_template(template_key, db=db)
    system_prompt = template_content.format(
        context=context,
        query=state.get("query", ""),
    )
    history = state.get("history") or []
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(
        {"role": item["role"], "content": str(item.get("content", ""))[:2000]}
        for item in history[-settings.HISTORY_MAX_TURNS:]
        if item.get("role") in {"user", "assistant"} and item.get("content")
    )
    messages.append({"role": "user", "content": state.get("query", "")})

    return {"messages": messages, "citations": citations, "trace": trace}


async def generate_node(state: AgentState, db=None) -> AgentState:
    prepared = await prepare_generation(state, db=db)
    if prepared.get("answer") is not None:
        return prepared

    from app.llm.client import chat

    try:
        answer = (await chat(prepared["messages"], session_id=state.get("session_id"))).strip()
    except Exception:  # noqa: BLE001
        answer = REJECT_ANSWER
    if not answer:
        answer = REJECT_ANSWER

    # 写操作未确认 → 不生成最终答案
    if state.get("needs_confirm") and not state.get("confirmed"):
        answer = "该操作需要您确认后才能执行，请确认。"

    trace = prepared["trace"]
    trace.append({"node": "generate", "detail": {"citations": len(prepared["citations"])}})
    return {"answer": answer, "citations": prepared["citations"], "trace": trace}


async def stream_generate_node(state: AgentState, db=None) -> AsyncIterator[str]:
    """Stream answer deltas while collecting the same persisted answer/citations."""
    prepared = await prepare_generation(state, db=db)
    if prepared.get("answer") is not None:
        state.update(prepared)
        answer = str(prepared["answer"])
        for offset in range(0, len(answer), 4):
            yield answer[offset : offset + 4]
        return

    if state.get("needs_confirm") and not state.get("confirmed"):
        state.update(
            {
                "answer": "该操作需要您确认后才能执行，请确认。",
                "citations": prepared["citations"],
                "trace": prepared["trace"],
            }
        )
        for offset in range(0, len(state["answer"]), 4):
            yield state["answer"][offset : offset + 4]
        return

    from app.llm.client import stream_chat

    answer_parts: list[str] = []
    try:
        async for delta in stream_chat(prepared["messages"], session_id=state.get("session_id")):
            answer_parts.append(delta)
            yield delta
    except Exception:  # noqa: BLE001
        # If no provider delta arrived, use the same explicit no-answer response as
        # an empty retrieval. If a stream failed mid-answer, surface the SSE error
        # instead of persisting a truncated answer as if it were complete.
        if answer_parts:
            raise
        answer = REJECT_ANSWER
        prepared["trace"].append(
            {"node": "generate", "detail": {"citations": len(prepared["citations"]), "llm_failed": True}}
        )
        state.update(
            {
                "answer": answer,
                "citations": prepared["citations"],
                "trace": prepared["trace"],
            }
        )
        yield answer
        return
    answer = "".join(answer_parts).strip()
    if not answer:
        answer = REJECT_ANSWER
    prepared["trace"].append(
        {"node": "generate", "detail": {"citations": len(prepared["citations"])}}
    )
    state.update(
        {
            "answer": answer,
            "citations": prepared["citations"],
            "trace": prepared["trace"],
        }
    )
