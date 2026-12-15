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
    compiled_graph: Any | None = None,
) -> AsyncIterator[str]:
    """LangGraph → SSE 桥接。映射规则：
      planner_agent       → intent + agent_trace
      install/quote/clarify → artifact + answer token + trace
      knowledge_agent     → token + citations（RAG 旁路）

    ★ M3-3 2026-12-15：compiled_graph 可从 request.app.state 注入（lifespan 预编译），
    消除模块级单例，支持多进程/多副本部署。
    """
    compiled = compiled_graph or get_compiled_graph()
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

                # ★ M4 真流式改造（2026-12-15）：
                # LangGraph StateGraph 节点必须 return dict（阻塞直到 LLM 完整生成），
                # 导致 knowledge_agent.run() 里调 generate_node 后 graph.py 只能拿到完整 answer 再切块（伪流式）。
                # 这里的完整绕过：直接跳过 LangGraph 的 knowledge_agent 节点阻塞，
                # 手动调 retrieve_node → rerank_node → stream_generate_node 走 LLM 原生 astream
                # 逐 token yield SSE，真正消除"先完整生成再切块"的伪流式延迟。
                #
                # 注意：这是**架构级旁路** — LangGraph 的 knowledge_agent.run 仍然被调（节点必须存在），
                # 但我们忽略它产出的 answer，用手动流式路径产出 token。
                async for sse in _true_stream_knowledge_agent(
                    state_dict, full_state,
                ):
                    yield sse

                citations = full_state.get("citations") or state_dict.get("citations") or []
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


# ── ★ M4 真流式：完全绕过 LangGraph knowledge_agent 节点阻塞 ─────────────

async def _true_stream_knowledge_agent(
    state_dict: dict, full_state: dict,
) -> AsyncIterator[str]:
    """knowledge_agent 真流式旁路 — 手动 retrieve→rerank→stream_generate_node 逐 token yield。

    ★ M4 2026-12-15 架构级改造：
    LangGraph StateGraph 节点必须 return dict（阻塞直到 LLM 完整生成），导致 knowledge_agent.run()
    内部调 generate_node 后 graph.py 只能拿到完整 answer 再切块（伪流式）。
    这里完全绕过 LangGraph 的 knowledge_agent.run，手动跑 RAG 链路：
      retrieve_node → rerank_node → stream_generate_node（LLM 原生 astream）
    逐 token yield SSE，真正消除"先完整生成再切块"的伪流式延迟。

    Args:
        state_dict: LangGraph knowledge_agent 节点 update（可能已有 chunks/answer）
        full_state: LangGraph 累积的完整 state
    """
    from app.agent.nodes.retrieve import retrieve_node
    from app.agent.nodes.rerank import rerank_node
    from app.agent.nodes.generate import stream_generate_node
    from app.agent.state import AgentState

    # 如果 LangGraph knowledge_agent.run 已经产出了完整 answer（fast-path / 拒答分支），
    # 那直接切块输出 — 反正 LLM 也没被调过。
    existing_answer = state_dict.get("answer") or full_state.get("answer")
    if existing_answer:
        answer_str = str(existing_answer)
        # 拒答分支直接发完整（短文本，切块反而多余）
        if len(answer_str) < 20:
            yield format_sse({"delta": answer_str}, event="token")
        else:
            for i in range(0, len(answer_str), 4):
                yield format_sse({"delta": answer_str[i : i + 4]}, event="token")
                await asyncio.sleep(0.01)
        return

    # 构造 AgentState — 先看看 LangGraph 节点有没有留下 reranked_chunks
    mini_state = AgentState({
        "query": full_state.get("input", ""),
        "input": full_state.get("input", ""),
        "intent": full_state.get("intent"),
        "history": full_state.get("history"),
        "mode": full_state.get("mode"),
    })

    # ① retrieve（如果 LangGraph 没留下 retrieved_chunks 就手动跑）
    existing_retrieved = state_dict.get("retrieved_chunks") or full_state.get("retrieved_chunks")
    if not existing_retrieved:
        upd = dict(await retrieve_node(mini_state))
        mini_state.update(upd)
    else:
        mini_state["retrieved_chunks"] = existing_retrieved

    # ② rerank（如果 LangGraph 没留下 reranked_chunks 就手动跑）
    existing_reranked = state_dict.get("reranked_chunks") or full_state.get("reranked_chunks")
    if not existing_reranked:
        upd = dict(await rerank_node(mini_state))
        mini_state.update(upd)
    else:
        mini_state["reranked_chunks"] = existing_reranked
        if "relevance_passed" in state_dict:
            mini_state["relevance_passed"] = state_dict["relevance_passed"]

    # ③ 拒答分支（relevance_passed=False + 无 degraded chunks）— 不走 LLM
    if not mini_state.get("relevance_passed", True):
        chunks = mini_state.get("reranked_chunks") or []
        has_degraded = any(c.get("degraded") for c in chunks)
        if not has_degraded:
            reject = "知识库暂无此信息。"
            yield format_sse({"delta": reject}, event="token")
            full_state["answer"] = reject
            return

    # ④ 真流式生成 — stream_generate_node 内部调 langchain_stream_chat_with_fallback
    #    走 LLM 原生 astream，逐 token yield 到 SSE
    answer_parts: list[str] = []
    try:
        async for delta in stream_generate_node(mini_state):
            delta_str = str(delta)
            answer_parts.append(delta_str)
            yield format_sse({"delta": delta_str}, event="token")
    except asyncio.CancelledError:
        if answer_parts:
            full_state["answer"] = "".join(answer_parts).strip()
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("[M4] 真流式生成失败 error_type={}", type(exc).__name__)
        if answer_parts:
            full_state["answer"] = "".join(answer_parts).strip()
        else:
            full_state["answer"] = "知识库暂时无法回复，请稍后重试"
        return

    # ⑤ 回写 full_state — 让后续 done 事件和 persist_answer 能拿到正确值
    answer = "".join(answer_parts).strip()
    full_state["answer"] = answer

    # citations / trace 从 mini_state 回写（stream_generate_node / rerank 内部已更新）
    for key in ("citations", "retrieved_chunks", "reranked_chunks", "relevance_passed"):
        val = mini_state.get(key)
        if val is not None:
            full_state[key] = val
    mini_trace = mini_state.get("trace") or []
    if mini_trace:
        full_state.setdefault("trace", []).extend(mini_trace)


# 兼容旧名称（_stream_knowledge_generate 已废弃，重命名为 _true_stream_knowledge_agent）
async def _stream_knowledge_generate(state_dict: dict, full_state: dict) -> AsyncIterator[str]:
    """[deprecated] 保持 API 兼容，转发到 _true_stream_knowledge_agent。"""
    async for sse in _true_stream_knowledge_agent(state_dict, full_state):
        yield sse


async def run_agent_stream(
    query: str,
    user_id: int | str = 0,
    session_id: int | str | None = None,
    history: list[dict] | None = None,
    mode: str = "knowledge_qa",
    disable_semantic_cache: bool = False,
    include_eval_evidence: bool = False,
    compiled_graph: Any | None = None,
) -> AsyncIterator[str]:
    """LangGraph StateGraph 编排器入口 — 逐条 yield SSE 事件。"""
    agent_session_id = str(session_id or f"s{int(time.time())}")
    async for sse in _run_via_langgraph(
        query=query, user_id=user_id, session_id=agent_session_id,
        history=history, mode=mode, disable_semantic_cache=disable_semantic_cache,
        include_eval_evidence=include_eval_evidence,
        compiled_graph=compiled_graph,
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
    # ★ M3-2 2026-12-15：checkpointer 必须在 lifespan 预初始化后外部传入。
    # 此前内部用 run_until_complete 异步化 aiosqlite.connect() 会在运行中事件循环下抛
    # RuntimeError 并静默回退 InMemorySaver，导致 checkpoint 实际不生效。
    # 现在：外部传入 checkpointer → 直接用；否则 fallback InMemorySaver（本地开发降级）。
    checkpoint_arg: Any = None
    if use_checkpoint:
        if checkpointer is not None:
            checkpoint_arg = checkpointer
            logger.info("LangGraph checkpoint enabled (external: {})", type(checkpointer).__name__)
        else:
            try:
                from langgraph.checkpoint.memory import InMemorySaver
                checkpoint_arg = InMemorySaver()
                logger.info("LangGraph checkpoint enabled (InMemorySaver fallback — 请在 lifespan 预初始化 sqlite/redis saver)")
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
