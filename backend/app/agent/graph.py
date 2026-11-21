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


async def run_agent_stream(query: str, user_id: int | str = 0) -> AsyncIterator[str]:
    """执行 Agent 状态机，逐条 yield SSE 事件。"""
    # 延迟导入节点，避免骨架启动期的循环/可选依赖问题
    from app.agent.nodes.generate import generate_node
    from app.agent.nodes.human_confirm import human_confirm_node
    from app.agent.nodes.intent import intent_node
    from app.agent.nodes.rerank import rerank_node
    from app.agent.nodes.retrieve import retrieve_node
    from app.agent.nodes.slot_filling import slot_filling_node
    from app.agent.nodes.tool_call import tool_call_node
    from app.agent.nodes.transfer import transfer_node

    state: AgentState = {"query": query, "user_id": user_id, "session_id": f"s{int(time.time())}", "trace": []}

    yield format_sse({"session_id": state["session_id"]}, event="start")

    # 1. 意图识别
    up = await intent_node(state)
    state.update(up)
    yield _trace_event("intent", {"intent": state["intent"], "confidence": state["intent_confidence"]})

    intent = state["intent"]

    # 2. 分支路由
    if intent == "transfer":
        up = await transfer_node(state)
        state.update(up)
        yield _trace_event("transfer", {"reason": state.get("transfer_reason", "")})
    elif intent in ("quote", "install_eval"):
        up = await slot_filling_node(state)
        state.update(up)
        yield _trace_event("slot_filling", {"missing": [], "complete": state.get("slots_complete")})
        if state.get("slots_complete"):
            up = await tool_call_node(state)
            state.update(up)
            yield _trace_event("tool_call", {"tool": state.get("tool_name"), "needs_confirm": state.get("needs_confirm")})
            if state.get("needs_confirm"):
                up = await human_confirm_node(state)
                state.update(up)
                yield _trace_event("human_confirm", {"confirmed": state.get("confirmed")})
    elif intent == "order_query":
        up = await tool_call_node(state)
        state.update(up)
        yield _trace_event("tool_call", {"tool": state.get("tool_name")})
    else:  # knowledge_qa / 未知
        up = await retrieve_node(state)
        state.update(up)
        yield _trace_event("retrieve", {"chunks": len(state.get("retrieved_chunks", []))})
        up = await rerank_node(state)
        state.update(up)
        yield _trace_event("rerank", {"top_score": 0, "passed": state.get("relevance_passed")})

    # 3. 回答合成
    up = await generate_node(state)
    state.update(up)
    yield _trace_event("generate", {"citations": len(state.get("citations", []))})

    # 4. 流式输出答案 token
    answer = state.get("answer", "")
    for i in range(0, len(answer), 4):
        yield format_sse({"delta": answer[i : i + 4]}, event="token")
        await asyncio.sleep(0.03)

    # 5. 引用来源
    yield format_sse({"citations": state.get("citations", [])}, event="citations")
    yield format_sse({"done": True, "trace": state.get("trace", [])}, event="done")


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
