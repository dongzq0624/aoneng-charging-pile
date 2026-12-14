"""Agent 状态图定义、编排、流式输出（多 Agent 简化版）。

拓扑（5 Agent + DAG，共 5 节点 + 2 条件边）：
  START → planner_agent ──┬── install_agent ──┬── quote_agent ── END
                          │                    ├── clarify_agent → END
                          │                    └── END
                          │
                          ├── quote_agent ── END   (quote 快速路径，跳过 install)
                          │
                          └── knowledge_agent ── END   (knowledge_qa 旁路)

5 个 Agent：
  PlannerAgent   → 意图识别 + 槽位提取
  InstallAgent   → 确定性容量评估 → capacity_report artifact
  QuoteAgent     → SKU 匹配 + 报价生成 → product_list / quote_card artifact
  ClarifyAgent   → 槽位缺失追问 → clarify artifact
  KnowledgeAgent → RAG 旁路独立运行

本文件职责：
  1. build_compiled_graph()：构建 LangGraph StateGraph 并编译
  2. _run_via_langgraph()：LangGraph → SSE 桥接
"""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator, Any

from app.agent.state import AgentState
from app.core.logging import get_logger
from app.core.sse import format_sse

logger = get_logger(__name__)

# ── Agent 节点名（SSE bridge 识别）────────────────────────────
_STAGE_NODE_NAMES = {"install_agent", "quote_agent", "clarify_agent"}


async def _run_via_langgraph(
    query: str,
    user_id: int | str,
    session_id: str,
    history: list[dict] | None,
    mode: str = "",
    disable_semantic_cache: bool = False,
    include_eval_evidence: bool = False,
) -> AsyncIterator[str]:
    """LangGraph → SSE 桥接。映射规则：
      planner_agent       → intent + agent_trace
      install/quote/clarify → artifact + answer token + trace
      knowledge_agent     → token + citations（RAG 旁路）
    """
    compiled = get_compiled_graph()
    config: dict[str, Any] = {
        "configurable": {"thread_id": session_id},
        "recursion_limit": 25,
    }

    initial: AgentState = {
        "query": query,
        "user_id": user_id,
        "session_id": session_id,
        "trace": [],
        "disable_semantic_cache": disable_semantic_cache,
        "include_eval_evidence": include_eval_evidence,
    }

    # 把外部传入的 history 作为图的首轮上下文种子注入（多轮槽位合并 / 澄清追问依赖它）。
    # 仅当该 thread 的 checkpoint 尚无历史时注入：history 通道是 append reducer，
    # 已有 checkpoint 历史时再注入会与之叠加造成重复（已用最小脚本验证）。
    if history:
        try:
            snap = await compiled.aget_state(config)
            prior = (snap.values or {}).get("history") if snap else None
        except Exception:  # noqa: BLE001
            prior = None
        if not prior:
            initial["history"] = list(history)

    yield format_sse({"session_id": session_id}, event="start")

    full_state: dict[str, Any] = {}
    emitted_artifact_keys: set[str] = set()

    async for node_updates in compiled.astream(initial, stream_mode="updates", config=config):
        for node_name, state_dict in node_updates.items():
            if not isinstance(state_dict, dict):
                continue
            full_state.update(state_dict)

            # ── 1) planner_agent ──────────────────────────────
            if node_name == "planner_agent":
                # 1a) 单独发 intent_detail（含 intent + confidence，给前端直接用）
                detail = state_dict.get("intent_detail", {})
                yield format_sse(detail, event="intent")
                yield format_sse(
                    {"node": "planner_agent", "detail": detail, "ts": time.time()},
                    event="agent_trace",
                )
                # 1b) 也要发 trace 列表里的剩余条目（_make_agent_node 追加的顶层 {agent, status}）
                # 跳过已手动 yield 的第一条（就是上面的 intent_detail），避免重复
                agent_trace = state_dict.get("trace") or []
                if isinstance(agent_trace, list):
                    for t in agent_trace[1:]:
                        if isinstance(t, dict):
                            yield format_sse(
                                {"node": t.get("node", node_name), "detail": t.get("detail", {}), "ts": time.time()},
                                event="agent_trace",
                            )
                continue

            # ── 2) Stage Agent（install / quote / clarify）──────
            if node_name in _STAGE_NODE_NAMES:
                # t_start：从进入 Agent 节点分支到所有 SSE 输出完成的总 wall-clock
                # 覆盖 run() + 打字机 sleep + 后续所有 yield
                # → 让 Agent e2e_ms 和 RAG knowledge_agent 口径统一（都含 token streaming）
                t_start = time.perf_counter()

                def _emit_artifact_if_new(a: dict) -> str | None:
                    if not isinstance(a, dict):
                        return None
                    atype = a.get("type", "unknown")
                    ano = a.get("no") or a.get("quote_no") or a.get("client_token") or ""
                    key = f"{atype}|{ano}"
                    if key in emitted_artifact_keys:
                        return None
                    emitted_artifact_keys.add(key)
                    return format_sse(a, event="artifact")

                art = state_dict.get("artifact")
                if art:
                    evt = _emit_artifact_if_new(art)
                    if evt:
                        yield evt

                answer = str(state_dict.get("answer", ""))
                if answer:
                    for i in range(0, len(answer), 4):
                        yield format_sse({"delta": answer[i : i + 4]}, event="token")
                        await asyncio.sleep(0.01)

                citations = state_dict.get("citations") or []
                if citations:
                    yield format_sse({"citations": citations}, event="citations")

                sd_detail = {}
                for k in ("intent", "intent_confidence", "slots", "missing_slots",
                          "capacity_report", "sku_list", "selected_skus"):
                    if k in state_dict:
                        v = state_dict[k]
                        if isinstance(v, (list, dict)):
                            v = len(v) if isinstance(v, list) else list(v.keys())
                        sd_detail[k] = v
                if sd_detail:
                    yield format_sse(
                        {"node": node_name, "detail": sd_detail, "ts": time.time()},
                        event="agent_trace",
                    )
                agent_trace = state_dict.get("trace") or []
                if isinstance(agent_trace, list):
                    for t in agent_trace:
                        if isinstance(t, dict):
                            yield format_sse(
                                {"node": t.get("node", node_name), "detail": t.get("detail", {}), "ts": time.time()},
                                event="agent_trace",
                            )

                # 2c) 统一口径：补充一条"完整 wall-clock"的顶层 trace
                # _make_agent_node 里的 duration_ms 只覆盖 run() 内部执行时间；
                # graph.py 里的打字机 sleep 在 run() 返回之后，导致 Agent e2e 比用户体感少 3-20s。
                # 这里 yield 一条同名顶层 trace（status=ok, duration_ms=完整 wall-clock），
                # 后端 top_by_name 取 max 自然选中这个更准确的值。
                # planner_agent 不打字机，不需要这步；knowledge_agent 打字机在 run() 内部，
                # duration_ms 已完整覆盖也不需要。
                t_total_ms = round((time.perf_counter() - t_start) * 1000, 2)
                yield format_sse(
                    {"node": node_name, "detail": {
                        "agent": node_name.replace("_agent", ""),
                        "duration_ms": t_total_ms,
                        "status": "ok",
                    }, "ts": time.time()},
                    event="agent_trace",
                )
                continue

            # ── 3) knowledge_agent（RAG 旁路独立）─────────────────
            if node_name == "knowledge_agent":
                if include_eval_evidence and state_dict.get("retrieval_evidence"):
                    yield format_sse(state_dict["retrieval_evidence"], event="retrieval_evidence")
                answer = str(state_dict.get("answer", ""))
                if answer:
                    for i in range(0, len(answer), 4):
                        yield format_sse({"delta": answer[i : i + 4]}, event="token")
                        await asyncio.sleep(0.01)
                citations = state_dict.get("citations") or []
                if citations:
                    yield format_sse({"citations": citations}, event="citations")
                # The node update contains the retrieval/rerank/generation trace.
                # Persisting only the synthetic marker above discarded every real
                # stage duration and rerank top_score, leaving observability empty.
                node_trace = state_dict.get("trace") or []
                emitted_knowledge_agent = False
                if isinstance(node_trace, list):
                    for item in node_trace:
                        if not isinstance(item, dict):
                            continue
                        trace_node = item.get("node")
                        detail = item.get("detail") or {}
                        if not isinstance(detail, dict):
                            detail = {}
                        # _make_agent_node records the actual full RAG wall clock
                        # as knowledge_agent_agent; the observability API expects
                        # the stable stage name knowledge_agent.
                        if trace_node == "knowledge_agent_agent":
                            trace_node = "knowledge_agent"
                            emitted_knowledge_agent = True
                        yield format_sse(
                            {"node": trace_node, "detail": detail, "ts": time.time()},
                            event="agent_trace",
                        )
                # Keep a marker for unusual/legacy agent implementations, while
                # avoiding a zero-duration duplicate when the real trace exists.
                if not emitted_knowledge_agent:
                    yield format_sse(
                        {"node": "knowledge_agent", "detail": {"source": "RAG"}, "ts": time.time()},
                        event="agent_trace",
                    )
                continue

    # done 事件不再传 trace——SSE agent_trace 事件已逐节点发出，chat.py 累积了完整 trace。
    # 避免 LangGraph updates 模式下 state.trace 因 list 覆盖 reducer 行为丢失 planner_agent 条目。
    yield format_sse({"done": True}, event="done")


async def run_agent_stream(
    query: str,
    user_id: int | str = 0,
    session_id: int | str | None = None,
    history: list[dict] | None = None,
    mode: str = "knowledge_qa",
    disable_semantic_cache: bool = False,
    include_eval_evidence: bool = False,
) -> AsyncIterator[str]:
    """LangGraph StateGraph 编排器入口 — 逐条 yield SSE 事件。"""
    agent_session_id = str(session_id or f"s{int(time.time())}")
    async for sse in _run_via_langgraph(
        query=query, user_id=user_id, session_id=agent_session_id,
        history=history, mode=mode, disable_semantic_cache=disable_semantic_cache,
        include_eval_evidence=include_eval_evidence,
    ):
        yield sse


# ── Agent 节点工厂：统一超时保护 + trace 追加 ──────────────────
def _make_agent_node(agent: Any, timeout: float = 30.0):
    """把 Agent 实例包装成 LangGraph 节点。

    - 统一 asyncio.wait_for 超时保护（默认 30s）
    - 超时降级：返回友好 answer + 记录 error
    """
    async def node(state: AgentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            result = await asyncio.wait_for(agent.run(state), timeout=timeout)
        except asyncio.TimeoutError:
            elapsed = round((time.perf_counter() - t0) * 1000, 2)
            logger.warning("[{}] 执行超时 {}s，返回降级 answer elapsed_ms={}", agent.name, timeout, elapsed)
            result = {
                "answer": "抱歉，处理超时了，麻烦您稍后再试。",
                "citations": [],
                "trace": [{"node": f"{agent.name}_agent", "detail": {"timeout": timeout, "duration_ms": elapsed, "status": "timeout"}}],
                "error": f"{agent.name} timed out after {timeout}s",
            }
        except Exception as exc:  # noqa: BLE001
            elapsed = round((time.perf_counter() - t0) * 1000, 2)
            logger.error("[{}] 执行异常 error_type={}: {} elapsed_ms={}", agent.name, type(exc).__name__, exc, elapsed)
            result = {
                "answer": "抱歉，处理出错了，请稍后再试。",
                "trace": [{"node": f"{agent.name}_agent", "detail": {"error": str(exc), "duration_ms": elapsed, "status": "error"}}],
                "error": f"{agent.name} error: {exc}",
            }

        elapsed = round((time.perf_counter() - t0) * 1000, 2)
        trace = list(result.get("trace") or [])
        trace.append({"node": f"{agent.name}_agent", "detail": {"agent": agent.name, "duration_ms": elapsed, "status": "ok"}})
        result["trace"] = trace

        _ans = result.get("answer") or ""
        if _ans and not result.get("history"):
            result["history"] = [{"role": "assistant", "content": _ans}]

        return result

    return node


def build_compiled_graph(
    use_checkpoint: bool = True,
    checkpoint_conn: str = "sqlite:///./aoneng_agent_checkpoint.db",
    interrupt_before: list[str] | None = None,
    checkpointer: Any | None = None,
):
    """编译 LangGraph StateGraph — 多 Agent 架构（5 Agent + DAG）。

    拓扑：
        START → planner_agent ──┬── install_agent ──┬── quote_agent ── END
                                │                    ├── clarify_agent → END
                                │                    └── END
                                ├── quote_agent ── END
                                └── knowledge_agent ── END
    """
    from langgraph.graph import StateGraph, END

    from app.agent.agents.planner_agent import PlannerAgent
    from app.agent.agents.install_agent import InstallAgent
    from app.agent.agents.quote_agent import QuoteAgent
    from app.agent.agents.clarify_agent import ClarifyAgent
    from app.agent.agents.knowledge_agent import KnowledgeAgent

    # ── planner_agent 完成后路由 ──────────────────────────────
    def _planner_next(state: AgentState) -> str:
        intent = (state.get("intent") or "knowledge_qa").strip()
        return {
            "knowledge_qa": "knowledge_agent",
            "install": "install_agent",
            "quote": "quote_agent",
            "install_then_quote": "install_agent",
        }.get(intent, "knowledge_agent")

    # ── install_agent 完成后路由 ──────────────────────────────
    def _install_next(state: AgentState) -> str:
        if state.get("error"):
            return END
        if state.get("missing_slots"):
            return "clarify_agent"
        if (state.get("capacity_report") or {}).get("capacity_ok") is False:
            return END
        intent = state.get("intent", "knowledge_qa")
        # ★ variant_planner 模式：
        #   - intent==install（纯容量评估）→ 只展示多方案，END
        #   - intent==install_then_quote → 继续走 quote_agent（从 capacity_report 推荐方案报价）
        cap = state.get("capacity_report") or {}
        if cap.get("mode") == "variant_planner" and intent != "install_then_quote":
            return END
        if intent == "install":
            return END
        return "quote_agent"

    # ── 构建 StateGraph ──────────────────────────────────────
    g = StateGraph(AgentState)
    g.add_node("planner_agent", _make_agent_node(PlannerAgent(), timeout=30))
    g.add_node("install_agent", _make_agent_node(InstallAgent(), timeout=45))
    g.add_node("quote_agent", _make_agent_node(QuoteAgent(), timeout=45))
    g.add_node("clarify_agent", _make_agent_node(ClarifyAgent(), timeout=15))
    g.add_node("knowledge_agent", _make_agent_node(KnowledgeAgent(), timeout=45))

    g.set_entry_point("planner_agent")

    # planner_agent → 3 条路径分支：knowledge 旁路 / install 入口 / quote 快速路径
    g.add_conditional_edges(
        "planner_agent", _planner_next,
        {
            "install_agent": "install_agent",
            "quote_agent": "quote_agent",
            "knowledge_agent": "knowledge_agent",
        },
    )

    # install_agent → 3 分支（END / clarify / quote）
    g.add_conditional_edges("install_agent", _install_next, {
        "quote_agent": "quote_agent",
        "clarify_agent": "clarify_agent",
        END: END,
    })

    # quote / clarify / knowledge → 固定边 END
    g.add_edge("quote_agent", END)
    g.add_edge("clarify_agent", END)
    g.add_edge("knowledge_agent", END)

    # ── checkpoint ──────────────────────────────────────────
    checkpoint_arg: Any = None
    if use_checkpoint:
        if checkpointer is not None:
            checkpoint_arg = checkpointer
            logger.info("LangGraph checkpoint enabled (external: {})", type(checkpointer).__name__)
        else:
            try:
                import aiosqlite
                from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
                _loop = asyncio.get_event_loop()
                _conn = _loop.run_until_complete(aiosqlite.connect("./aoneng_agent_checkpoint.db"))
                _loop.run_until_complete(_conn.execute("PRAGMA journal_mode=WAL;"))
                checkpoint_arg = AsyncSqliteSaver(_conn)
                logger.info("LangGraph checkpoint enabled (AsyncSqliteSaver WAL)")
            except Exception:  # noqa: BLE001
                try:
                    from langgraph.checkpoint.memory import InMemorySaver
                    checkpoint_arg = InMemorySaver()
                    logger.info("LangGraph checkpoint enabled (InMemorySaver fallback)")
                except Exception as exc2:  # noqa: BLE001
                    logger.warning("LangGraph checkpoint disabled, error_type={}", type(exc2).__name__)

    compiled = g.compile(
        checkpointer=checkpoint_arg,
        interrupt_before=interrupt_before or None,
        name="aoneng-charging-pile-v4-multi-agent",
    )
    logger.info("LangGraph multi-agent compiled nodes={}", list(g.nodes))
    return compiled


# ── 模块级单例 ──
_COMPILED_GRAPH: Any | None = None


def get_compiled_graph(checkpointer: Any | None = None) -> Any:
    """获取已编译的 LangGraph 单例（首次调用时创建）。"""
    global _COMPILED_GRAPH
    if _COMPILED_GRAPH is None:
        _COMPILED_GRAPH = build_compiled_graph(checkpointer=checkpointer)
    return _COMPILED_GRAPH
