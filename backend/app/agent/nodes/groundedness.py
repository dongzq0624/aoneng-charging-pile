"""Groundedness 校验节点（LLM 自证方案，2026-11-25 升级）。

当前主路径：用 LLM（默认百炼 qwen-turbo，低成本 ~0.0003 元/次）让模型自证回答是否基于检索内容。
降级兜底（遗留）：keyword_overlap × 0.4 + embedding_cosine × 0.6 轻量规则。

策略：
1. 先尝试 LLM 自证（调用小模型，低成本快返回）
2. LLM 不可用时降级为轻量规则方案
3. score ≥ 0.45 通过；< 0.45 不通过（已从 0.6 下调：fallback 是降级兜底，精度不如 LLM 自证，阈值应该更宽松）
4. 不阻断主链路（用户体验优先），只做 state 标记 + SSE done 事件携带结果
"""
from __future__ import annotations

import asyncio
import json
import re
import time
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
    node_t0 = time.perf_counter()
    answer = str(state.get("answer") or "").strip()
    reranked = state.get("reranked_chunks") or []
    if not answer or not reranked:
        node_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
        return {
            "groundedness_score": None,
            "groundedness_passed": True,
            # delta 模式：只返回本节点新增条目，由 operator.add reducer 追加到 state.trace
            "trace": [{
                "node": "groundedness",
                "detail": {
                    "score": None,
                    "passed": True,
                    "method": "skipped",
                    "duration_ms": node_elapsed,
                },
            }],
        }

    contexts = [c.get("content", "") for c in reranked if c.get("content")]
    context_count = len(contexts)

 # 上下文本身为空 → 直接判定不通过，失败原因明确
    if not contexts:
        node_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
        return {
            "groundedness_score": 0.0,
            "groundedness_passed": False,
            "groundedness_method": "no_context",
            "groundedness_detail": {"method": "no_context"},
            "trace": [{
                "node": "groundedness",
                "detail": {
                    "score": 0.0,
                    "passed": False,
                    "method": "no_context",
                    "failure_reason": "no_context",
                    "context_count": 0,
                    "duration_ms": node_elapsed,
                },
            }],
        }

 # 先尝试 LLM 自证
    result = await _llm_based_groundedness(answer, contexts)
    score = result.get("score", -1.0)

 # LLM 失败/超时 → 降级
    if score < 0:
        fallback = await _fallback_groundedness(answer, contexts)
        result = {**fallback, "llm_fallback": True, "llm_error": result.get("error")}
        score = result["score"]

    passed = score >= 0.45

 # 推导失败原因（用于观测面板归因）
    failure_reason = None
    if not passed:
        method = result.get("method", "unknown")
        if method == "no_context":
            failure_reason = "no_context"
        elif method == "llm":
            # LLM 自证模式：从 supported 数组判断
            supported = result.get("supported") or []
            unsupported_count = sum(1 for s in supported if not s)
            if context_count <= 1:
                # 检索上下文本身就少，大概率是检索侧问题
                failure_reason = "context_insufficient"
            else:
                # 上下文足够但仍有 unsupported → 更偏向生成侧编造
                failure_reason = "generation_hallucination" if unsupported_count > 0 else "unknown"
        elif method == "fallback":
            # 降级轻量方案无法精确拆分 → 统一归为 context_insufficient（保守）
            failure_reason = "context_insufficient"
        else:
            failure_reason = "unknown"

    from app.core.logging import get_logger

    logger = get_logger(__name__)
    logger.info(
        "Groundedness 检查 score={} method={} passed={} failure_reason={} answer_len={} context_count={}",
        score, result.get("method"), passed, failure_reason, len(answer), context_count,
    )

    node_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
    return {
        "groundedness_score": round(score, 4),
        "groundedness_passed": passed,
        "groundedness_method": result.get("method"),
        "groundedness_detail": result,
        # delta 模式：只返回本节点新增条目，由 operator.add reducer 追加到 state.trace
        "trace": [{
            "node": "groundedness",
            "detail": {
                "score": round(score, 4),
                "passed": passed,
                "method": result.get("method"),
                "llm_fallback": bool(result.get("llm_fallback")),
                "failure_reason": failure_reason,
                "context_count": context_count,
                "duration_ms": node_elapsed,
            },
        }],
    }
