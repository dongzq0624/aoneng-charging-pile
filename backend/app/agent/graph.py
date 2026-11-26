"""Agent 状态图定义、编译、流式输出（方案 6.1）。

骨架实现：
  - run_agent_stream：手搓异步状态机，按方案 6.1 流转节点并以 SSE 事件输出，
    不依赖 langgraph 即可运行（便于无 AI 依赖时验证全链路）。
  - build_compiled_graph：当安装 langgraph 时，编译为真实 StateGraph（stream_mode="updates"），
    生产环境切换至此。双轨制：编排器优先，失败回退（经验 1269611）。
"""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator

from app.agent.state import AgentState
from app.core.logging import get_logger
from app.core.sse import format_sse

logger = get_logger(__name__)


def _trace_event(node: str, detail: dict) -> str:
    return format_sse({"node": node, "detail": detail, "ts": time.time()}, event="agent_trace")


def _elapsed_ms(started_at: float) -> float:
    return round((time.perf_counter() - started_at) * 1000, 2)


def _record_stage_duration(state: AgentState, node: str, duration_ms: float) -> None:
    """Attach timing to the existing node trace without changing its result or route."""
    for entry in reversed(state.get("trace", [])):
        if entry.get("node") == node:
            detail = entry.setdefault("detail", {})
            detail["duration_ms"] = duration_ms
            return


async def run_agent_stream(
    query: str,
    user_id: int | str = 0,
    session_id: int | str | None = None,
    history: list[dict] | None = None,
    mode: str = "knowledge_qa",
) -> AsyncIterator[str]:
    """执行 Agent 状态机，逐条 yield SSE 事件。"""
    # 延迟导入节点，避免骨架启动期的循环/可选依赖问题
    from app.agent.nodes.generate import stream_generate_node
    from app.agent.nodes.rerank import rerank_node
    from app.agent.nodes.retrieve import retrieve_node
    from app.agent.nodes.slot_filling import slot_filling_node
    from app.agent.nodes.tool_call import tool_call_node
    from app.agent.nodes.transfer import transfer_node

    agent_session_id = str(session_id or f"s{int(time.time())}")
    # Langfuse trace_id（以 session_id 为 seed 稳定生成，从 contextvar 拿）
    langfuse_trace_id: str | None = None
    try:
        from app.core.observability import get_current_trace_id
        langfuse_trace_id = get_current_trace_id()
    except Exception:
        pass

    state: AgentState = {
        "query": query,
        "user_id": user_id,
        "session_id": agent_session_id,
        "history": history or [],
        "requested_mode": mode,
        "trace": [],
        "langfuse_trace_id": langfuse_trace_id,
    }

    yield format_sse({"session_id": agent_session_id}, event="start")

    # state.trace 开头注入 meta entry：Langfuse trace_id / session_id 供观测看板消费
    state["trace"].append({
        "node": "meta",
        "detail": {
            "session_id": agent_session_id,
            "langfuse_trace_id": langfuse_trace_id,
        },
    })

    # 1. 显式能力选择：用户未选择工具能力时始终走知识库问答。
    stage_started = time.perf_counter()
    state["intent"] = mode
    state["intent_confidence"] = 1.0
    intent_ms = _elapsed_ms(stage_started)
    intent_detail = {
        "intent": mode,
        "confidence": 1.0,
        "explicit": mode != "knowledge_qa",
        "duration_ms": intent_ms,
    }
    state["trace"].append({"node": "intent", "detail": intent_detail})
    logger.info("Agent stage=intent elapsed_ms={} mode={}", intent_ms, mode)
    yield _trace_event("intent", intent_detail)

    intent = state["intent"]
    slot_query = _clarification_context(mode, query, history or [])

    # 2. 分支路由
    if intent == "transfer":
        up = await transfer_node(state)
        state.update(up)
        yield _trace_event("transfer", {"reason": state.get("transfer_reason", "")})
    elif intent in ("quote", "install_eval"):
        slots = _extract_tool_slots(intent, slot_query)
        if (
            intent == "quote"
            and slots.get("product_model")
            and slots.get("quantity")
            and slots["product_model"] in {"AEV-7K", "AEV-11K", "AEV-120K"}
        ):
            from app.agent.tools import dispatch

            product = await dispatch("query_product", {"sku": slots["product_model"]})
            slots = {
                "product_model": slots["product_model"],
                "quantity": slots["quantity"],
                "skus": [
                    {
                        "sku": slots["product_model"],
                        "price": int(product.get("price") or 0),
                        "qty": slots["quantity"],
                    }
                ],
                "install_items": [],
                "discount": 1.0,
            }
        elif intent == "quote" and slots.get("product_model"):
            slots["product_model"] = None
        state["slots"] = slots
        up = await slot_filling_node(state)
        state.update(up)
        yield _trace_event(
            "slot_filling",
            {
                "missing": state.get("missing_slots", []),
                "complete": state.get("slots_complete"),
            },
        )
        if state.get("slots_complete"):
            up = await tool_call_node(state)
            state.update(up)
            yield _trace_event("tool_call", {"tool": state.get("tool_name"), "needs_confirm": state.get("needs_confirm")})
            result = state.get("tool_result") or {}
            if result.get("error"):
                state["answer"] = "能力暂时无法完成，请检查所需信息后重试。"
            elif intent == "install_eval":
                if result.get("passed"):
                    state["answer"] = "根据您提供的信息，当前安装条件符合评估规则。"
                else:
                    reasons = result.get("suggestions") or ["请补充安装条件后再评估。"]
                    state["answer"] = "当前安装条件尚未全部满足：\n" + "\n".join(
                        f"- {reason}" for reason in reasons
                    )
            else:
                total = int(result.get("total_amount") or 0)
                state["answer"] = (
                    f"报价方案已生成：{slots['product_model']} × {slots['quantity']} 台，"
                    f"产品金额合计 ¥{total / 100:,.2f}。此报价为待确认方案。"
                )
        else:
            state["answer"] = state.get("clarifying_question", "请补充完成该能力所需的信息。")
    elif intent == "order_query":
        order_no = _extract_order_number(slot_query)
        if not order_no:
            state["answer"] = "请提供订单号或施工单号，我才能为您查询进度。"
            yield _trace_event("slot_filling", {"missing": ["order_no"], "complete": False})
        else:
            state["slots"] = {"order_no": order_no}
            up = await tool_call_node(state)
            state.update(up)
            yield _trace_event("tool_call", {"tool": state.get("tool_name")})
            result = state.get("tool_result") or {}
            if result.get("error"):
                state["answer"] = "订单查询暂时失败，请稍后重试。"
            else:
                state["answer"] = (
                    f"订单 {result.get('order_no', order_no)} 当前状态：{result.get('status', '未知')}；"
                    f"进度 {result.get('progress', '未知')}%；当前环节：{result.get('current_step', '暂无信息')}。"
                )
    else:  # knowledge_qa / 未知
        stage_started = time.perf_counter()
        up = await retrieve_node(state)
        retrieve_ms = _elapsed_ms(stage_started)
        state.update(up)
        _record_stage_duration(state, "retrieve", retrieve_ms)
        logger.info("Agent stage=retrieve elapsed_ms={} session_id={}", retrieve_ms, agent_session_id)
        yield _trace_event(
            "retrieve",
            {"chunks": len(state.get("retrieved_chunks", [])), "duration_ms": retrieve_ms},
        )

        stage_started = time.perf_counter()
        up = await rerank_node(state)
        rerank_ms = _elapsed_ms(stage_started)
        state.update(up)
        _record_stage_duration(state, "rerank", rerank_ms)
        logger.info("Agent stage=rerank elapsed_ms={} session_id={}", rerank_ms, agent_session_id)
        reranked = state.get("reranked_chunks") or []
        yield _trace_event(
            "rerank",
            {
                "top_score": reranked[0].get("score", 0) if reranked else 0,
                "passed": state.get("relevance_passed"),
                "duration_ms": rerank_ms,
            },
        )

    # 3. 回答合成
    generate_ms = 0.0
    streamed_answer = False
    if state.get("answer") is None:
        stage_started = time.perf_counter()
        async for delta in stream_generate_node(state):
            streamed_answer = True
            yield format_sse({"delta": delta}, event="token")
        generate_ms = _elapsed_ms(stage_started)
        _record_stage_duration(state, "generate", generate_ms)
        logger.info("Agent stage=generate elapsed_ms={} session_id={}", generate_ms, agent_session_id)

    # 统一 yield generate trace（不论是否流式返回过）
    generate_detail = {
        "citations": len(state.get("citations", [])),
        "duration_ms": generate_ms,
        "context_chars": sum(
            len(c.get("content", "") or "")
            for c in (state.get("reranked_chunks") or [])
        ),
        "intent": state.get("intent"),
    }
    # 确保 state.trace 里也有（_record_stage_duration 只挂耗时，补 detail 字段）
    for entry in state.get("trace", []):
        if entry.get("node") == "generate":
            entry.setdefault("detail", {}).update(generate_detail)
            break
    else:
        state["trace"].append({"node": "generate", "detail": generate_detail})
    yield _trace_event("generate", generate_detail)

    # 3.5 Groundedness 校验（P1 优化）— 检查 LLM 输出是否基于检索内容
    groundedness_ms = 0.0
    stage_started = time.perf_counter()
    try:
        from app.agent.nodes.groundedness import groundedness_node

        up = await groundedness_node(state)
        state.update(up)
        groundedness_ms = _elapsed_ms(stage_started)
        logger.info(
            "Agent stage=groundedness elapsed_ms={} score={} session_id={}",
            groundedness_ms, state.get("groundedness_score"), agent_session_id,
        )
        groundedness_detail = {
            "score": state.get("groundedness_score"),
            "passed": state.get("groundedness_passed"),
            "duration_ms": groundedness_ms,
        }
        # 既要 yield SSE 事件给前端，也要 append 到 state.trace 持久化（供观测看板统计）
        state["trace"].append({"node": "groundedness", "detail": groundedness_detail})
        yield _trace_event("groundedness", groundedness_detail)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Groundedness 检查跳过 error_type={}", type(exc).__name__)

    # 4. 流式输出答案 token
    answer = state.get("answer", "")
    if not streamed_answer:
        for i in range(0, len(answer), 4):
            yield format_sse({"delta": answer[i : i + 4]}, event="token")
            await asyncio.sleep(0.03)

    # 5. 引用来源
    yield format_sse({"citations": state.get("citations", [])}, event="citations")
    yield format_sse({"done": True, "trace": state.get("trace", [])}, event="done")


def _extract_order_number(query: str) -> str | None:
    """仅从订单查询文本中提取显式编号，不将缺号请求送入 mock 查询。"""
    import re

    match = re.search(
        r"\b[A-Za-z]{1,6}\d{6,}\b|\b[A-Za-z]{1,6}(?:[-_][A-Za-z0-9]{2,}){1,4}\b|\b\d{8,}\b",
        query,
    )
    return match.group(0) if match else None


def _clarification_context(mode: str, query: str, history: list[dict]) -> str:
    """只在上一轮明确追问当前能力的缺参时，沿用最近一条用户输入补齐槽位。"""
    if not history or history[-1].get("role") != "assistant":
        return query

    prompt = str(history[-1].get("content") or "")
    if mode == "order_query":
        is_clarifying = "订单号" in prompt or "施工单号" in prompt
    else:
        is_clarifying = "请补充以下信息" in prompt
    if not is_clarifying:
        return query

    previous_user = next(
        (str(item.get("content") or "") for item in reversed(history[:-1]) if item.get("role") == "user"),
        "",
    )
    return f"{previous_user}\n{query}" if previous_user else query


def _extract_tool_slots(intent: str, query: str) -> dict:
    """从当前明确选择的能力消息提取保守、可验证的结构化参数。"""
    import re

    if intent == "quote":
        model = re.search(r"\b[A-Z]{2,}-?\d{1,4}[A-Z]?\b", query, re.IGNORECASE)
        quantity = re.search(r"(?:数量\s*)?(\d+)\s*(?:台|套|个|$)", query)
        return {
            "product_model": re.sub(r"^AEV-?", "AEV-", model.group(0).upper()) if model else None,
            "quantity": int(quantity.group(1)) if quantity else None,
        }

    meter = re.search(r"(\d+(?:\.\d+)?)\s*(?:kW|千瓦)", query, re.IGNORECASE)
    parking_type = None
    if any(word in query for word in ("固定车位", "租赁车位", "自有车位")):
        parking_type = "fixed" if "固定车位" in query or "自有车位" in query else "rented_fixed"
    property_permit = _yes_no_value(query, ("物业许可", "物业同意", "物业批准"))
    grounding = _yes_no_value(query, ("可靠接地", "接地条件"))
    return {
        "meter_capacity_kw": float(meter.group(1)) if meter else None,
        "parking_type": parking_type,
        "has_property_permit": property_permit,
        "has_grounding": grounding,
    }


def _yes_no_value(query: str, phrases: tuple[str, ...]) -> bool | None:
    negative_phrases = (
        "没有物业许可",
        "物业未许可",
        "物业不许可",
        "物业未批准",
        "物业不批准",
        "物业不同意",
        "物业不允许",
        "没有可靠接地",
        "无可靠接地",
        "不可靠接地",
        "不具备可靠接地",
        "没有接地条件",
        "无接地条件",
        "不具备接地条件",
    )
    if any(phrase in query for phrase in negative_phrases):
        return False
    for phrase in phrases:
        if phrase in query:
            return True
    return None


def build_compiled_graph():
    """编译 LangGraph StateGraph（需安装 langgraph）。生产环境用此替换手搓流。"""
    from langgraph.graph import StateGraph, END  # type: ignore

    from app.agent.nodes.generate import generate_node
    from app.agent.nodes.intent import intent_node
    from app.agent.nodes.rerank import rerank_node
    from app.agent.nodes.retrieve import retrieve_node

    g = StateGraph(AgentState)
    g.add_node("intent", intent_node)
    g.add_node("retrieve", retrieve_node)
    g.add_node("rerank", rerank_node)
    g.add_node("generate", generate_node)
    g.set_entry_point("intent")
    # TODO: 补全条件边（cond_edges）与其余节点，完成真实编译
    g.add_edge("intent", "retrieve")
    g.add_edge("retrieve", "rerank")
    g.add_edge("rerank", "generate")
    g.add_edge("generate", END)
    return g.compile()
