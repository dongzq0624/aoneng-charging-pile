"""Knowledge Agent — 通用 RAG 知识问答。

故障排查、产品对比、政策解读 — 不调工具，走 Milvus 检索 → Rerank → generate。

Groundedness（忠实度自证）已从主链路摘掉，改为后台 asyncio 任务：
主链路在 generate 返回 answer 后立即结束（用户秒级看到答案），
groundedness 在后台跑（可能花 8-10s），结果**不写入主 trace**——
观测面板的 groundedness 指标改为统计「后台任务完成的 groundedness 节点 trace」
（这些 trace 直接写入 ChatMessage.agent_trace，不走主链路）。
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from app.agent.agents import SubAgent
from app.agent.state import AgentState
from app.core.logging import get_logger

KNOWLEDGE_PROMPT = """你是奥能电源的**知识库问答助手**。
基于检索到的知识库内容回答用户问题。如果检索不到相关内容，诚实告知。
回答时要引用来源文档。"""

logger = get_logger(__name__)


class KnowledgeAgent(SubAgent):
    name = "knowledge"
    description = "知识库 RAG 问答（故障排查 / 产品知识 / 政策）"

    def system_prompt(self, state: AgentState) -> str:
        return KNOWLEDGE_PROMPT

    def tool_names(self) -> list[str]:
        return []  # 纯 RAG，不调工具

    @staticmethod
    def _spawn_groundedness_background(state_snapshot: dict[str, Any]) -> asyncio.Task:
        """把 groundedness 自证作为后台 asyncio 任务跑。

        为什么不进主链路？
          - groundedness 最坏情况耗时 8-10s（LLM 超时 + fallback），占了 RAG 主链路 E2E 的 60-70%
          - groundedness 结果不阻断 answer 返回（用户体验优先），用户根本不需要等它
          - 改成后台后，用户看到 answer 的时间直接砍掉 groundedness 的耗时

        后台任务做了什么：
          - 跑完 groundedness_node → 拿到 trace 条目（含 duration_ms / failure_reason / context_count）
          - 追加到当前 event loop 的 ChatMessage 持久化（通过 ChatMessage.agent_trace merge）
          - 异常全吞（logger.error），绝不影响 SSE 流
        """

        async def _run():
            node_t0 = time.perf_counter()
            try:
                from app.agent.nodes.groundedness import groundedness_node

                # 用 state_snapshot（主链路跑出来的 answer + citations + reranked_chunks）
                # groundedness_node 需要的是 state["answer"]、state["reranked_chunks"]
                g_state: dict[str, Any] = {
                    "answer": state_snapshot.get("answer", ""),
                    "reranked_chunks": state_snapshot.get("reranked_chunks") or [],
                }
                g_result = await groundedness_node(g_state)
                g_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)

                # 尝试写入 ChatMessage.agent_trace（观测面板从这里读 groundedness 指标）
                # 必须在同一个 event loop 里跑
                try:
                    from sqlalchemy import select, update
                    from app.core.database import AsyncSessionLocal
                    from app.models.db.session import ChatMessage

                    session_id = state_snapshot.get("session_id")
                    if not session_id:
                        logger.warning("groundedness_bg: 无 session_id，跳过 DB 持久化")
                        return

                    # 找这条 session 最新一条 assistant 消息
                    async with AsyncSessionLocal() as db:
                        msgs = (await db.execute(
                            select(ChatMessage).where(
                                ChatMessage.session_id == int(session_id),
                                ChatMessage.role == "assistant",
                            ).order_by(ChatMessage.created_at.desc()).limit(1)
                        )).scalars().all()
                        if not msgs:
                            logger.warning("groundedness_bg: session {} 无 assistant 消息", session_id)
                            return
                        msg = msgs[0]
                        existing_trace = (msg.agent_trace or []) if isinstance(msg.agent_trace, list) else []
                        # 只追加 groundedness 的 trace 条目（不覆盖已有的 retrieve/rerank/generate）
                        g_trace_entries = g_result.get("trace") or []
                        # 已经是 list[dict]，直接 append
                        merged = list(existing_trace) + [
                            {**entry, "detail": {**(entry.get("detail") or {}), "bg": True, "duration_ms": g_elapsed}}
                            for entry in g_trace_entries
                        ]
                        msg.agent_trace = merged
                        await db.commit()
                        logger.info(
                            "groundedness_bg: session={} score={} passed={} method={} elapsed={}ms",
                            session_id, g_result.get("groundedness_score"),
                            g_result.get("groundedness_passed"),
                            g_result.get("groundedness_method"), g_elapsed,
                        )
                except Exception as db_exc:  # noqa: BLE001
                    logger.error("groundedness_bg: DB 持久化失败 error_type={}: {}", type(db_exc).__name__, db_exc)

            except Exception as exc:  # noqa: BLE001 — 后台任务不能炸主流程
                bg_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
                logger.error(
                    "groundedness_bg: 后台任务异常 error_type={}: {} elapsed={}ms",
                    type(exc).__name__, exc, bg_elapsed,
                )

        task = asyncio.get_running_loop().create_task(_run())
        # 防止 "Task exception was never retrieved" 警告
        task.add_done_callback(lambda t: t.exception() if t.exception() else None)
        return task

    async def run(self, state: AgentState) -> dict:
        from app.agent.nodes.retrieve import retrieve_node
        from app.agent.nodes.rerank import rerank_node
        from app.agent.nodes.generate import generate_node

        run_t0 = time.perf_counter()

        merged_trace: list[dict] = []
        for node_fn in (retrieve_node, rerank_node):
            upd = dict(await node_fn(state))
            merged_trace.extend(upd.pop("trace", []) or [])
            state.update(upd)

        # generate 必须在 retrieve/rerank 之后（需要 reranked_chunks）
        result = dict(await generate_node(state))
        merged_trace.extend(result.pop("trace", []) or [])
        state.update(result)  # answer / citations 写入 state，供后台 groundedness 读取

        # ── 核心改造：groundedness 改为后台任务 ──
        # 主链路到此结束（用户拿到 answer，done 事件即将 yield）
        # groundedness 后台跑完后通过 ChatMessage.agent_trace 持久化
        self._spawn_groundedness_background(dict(state))

        total_elapsed = round((time.perf_counter() - run_t0) * 1000, 2)
        # knowledge_agent 顶层整体耗时（不含后台 groundedness）
        merged_trace.append({
            "node": "knowledge_agent",
            "detail": {
                "agent": self.name,
                "duration_ms": total_elapsed,
                "status": "ok",
                "groundedness": "background",  # 观测面板标识：groundedness 已剥离到后台
            },
        })
        result["trace"] = merged_trace
        return result

