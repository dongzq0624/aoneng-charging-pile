"""Groundedness 校验节点（LLM 自证方案，2026-11-25 升级）。

当前主路径：用 LLM（默认百炼 qwen-turbo，低成本 ~0.0003 元/次）让模型自证回答是否基于检索内容。
降级兜底（遗留）：keyword_overlap × 0.4 + embedding_cosine × 0.6 轻量规则。

策略：
1. 先尝试 LLM 自证（调用小模型，低成本快返回）
2. LLM 不可用时降级为轻量规则方案
3. score ≥ 0.6 通过；0.4~0.6 标记为弱支撑；< 0.4 不通过
4. 不阻断主链路（用户体验优先），只做 state 标记 + SSE done 事件携带结果
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any

# ---------- v1 轻量方案（降级兜底）----------

_TOKEN_RE = re.compile(
    r"[a-zA-Z0-9][a-zA-Z0-9._/-]*|[\u4e00-\u9fff]+"
)

def _extract_terms(text: str) -> set[str]:
    terms: set[str] = set()
    for match in _TOKEN_RE.findall((text or "").lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", match):
            if len(match) == 1:
                terms.add(match)
            else:
                for i in range(len(match) - 1):
                    terms.add(match[i : i + 2])
        else:
            if len(match) >= 2:
                terms.add(match)
    return terms

def _keyword_overlap(answer: str, contexts: list[str]) -> float:
    answer_terms = _extract_terms(answer)
    if not answer_terms:
        return 0.0
    context_text = " ".join(contexts).lower()
    hit = sum(1 for t in answer_terms if t in context_text)
    return hit / len(answer_terms)

async def _llm_based_groundedness(answer: str, contexts: list[str]) -> dict[str, Any]:
    """LLM 自证：让小模型判断回答中的每个陈述是否被上下文支撑。"""
    from app.llm.langchain_llm import langchain_chat_with_fallback

    context_text = "\n---\n".join(
        f"[片段{i+1}] {c[:400]}" for i, c in enumerate(contexts[:4]) if c
    )
    if not context_text:
        return {"score": 0.0, "method": "llm", "error": "无检索上下文"}

    check_prompt = f"""你是一个事实核查助手。给定"参考上下文"和"AI 回答"，检查回答中的每个独立陈述是否被上下文支撑。

规则：
1. 把回答拆成 2-5 个独立事实陈述（每个是一个完整句子或事实点）
2. 对每个陈述判断：true=被上下文支撑 / false=上下文未提及
3. score = 被支撑的陈述数 / 总陈述数
4. 只输出 JSON，不要任何解释文字

参考上下文：
{context_text}

AI 回答：
{answer[:800]}

输出严格 JSON：
{{"claims": ["陈述1", "陈述2", ...], "supported": [true/false, ...], "score": 0.0~1.0}}"""

 # 用备源（百炼 qwen-plus）或主源都可，成本差异不大
    try:
        resp = await asyncio.wait_for(
            langchain_chat_with_fallback(
                [{"role": "user", "content": check_prompt}],
                temperature=0.0, max_tokens=256, timeout=8.0,
            ),
            timeout=10.0,
        )
 # 尝试提取 JSON
        json_match = re.search(r"\{[\s\S]*\}", resp)
        if not json_match:
            return {"score": 0.0, "method": "llm", "error": "无法解析 LLM 输出", "raw": resp[:200]}
        data = json.loads(json_match.group())
        score = float(data.get("score", 0.0))
        claims = data.get("claims", [])
        supported = data.get("supported", [])
        return {"score": score, "method": "llm", "claims": claims, "supported": supported}
    except asyncio.TimeoutError:
        return {"score": -1.0, "method": "llm", "error": "timeout"}
    except Exception as exc:  # noqa: BLE001
        return {"score": -1.0, "method": "llm", "error": f"{type(exc).__name__}: {exc}"}

async def _fallback_groundedness(answer: str, contexts: list[str]) -> dict[str, Any]:
    """v1 轻量兜底方案。"""
    import numpy as np
    from app.llm.embedding import embed

    kw_overlap = _keyword_overlap(answer, contexts)
    emb_cosine = 0.0
    try:
        ans_vec = np.array((await embed([answer]))[0], dtype=np.float32)
        ctx_vecs = await embed(contexts[:3])
        best = 0.0
        for cv in ctx_vecs:
            cv_arr = np.array(cv, dtype=np.float32)
            denom = float(np.linalg.norm(ans_vec) * np.linalg.norm(cv_arr))
            if denom > 0:
                sim = float(np.dot(ans_vec, cv_arr) / denom)
                best = max(best, sim)
        emb_cosine = best
    except Exception:
        emb_cosine = kw_overlap

    score = round(0.4 * kw_overlap + 0.6 * emb_cosine, 4)
    return {
        "score": score,
        "method": "fallback",
        "keyword_overlap": round(kw_overlap, 4),
        "embedding_cosine": round(emb_cosine, 4),
    }

async def groundedness_node(state: dict[str, Any]) -> dict[str, Any]:
    """Groundedness 主入口：LLM 自证优先 → 轻量降级兜底。"""
    answer = str(state.get("answer") or "").strip()
    reranked = state.get("reranked_chunks") or []
    if not answer or not reranked:
        return {"groundedness_score": None, "groundedness_passed": True}

    contexts = [c.get("content", "") for c in reranked if c.get("content")]

 # 先尝试 LLM 自证
    result = await _llm_based_groundedness(answer, contexts)
    score = result.get("score", -1.0)

 # LLM 失败/超时 → 降级
    if score < 0:
        fallback = await _fallback_groundedness(answer, contexts)
        result = {**fallback, "llm_fallback": True, "llm_error": result.get("error")}
        score = result["score"]

    passed = score >= 0.6
    from app.core.logging import get_logger

    logger = get_logger(__name__)
    logger.info(
        "Groundedness 检查 score={} method={} passed={} answer_len={}",
        score, result.get("method"), passed, len(answer),
    )

    return {
        "groundedness_score": round(score, 4),
        "groundedness_passed": passed,
        "groundedness_method": result.get("method"),
        "groundedness_detail": result,
    }
