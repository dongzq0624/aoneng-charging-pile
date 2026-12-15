"""Knowledge Agent — 通用 RAG 知识问答。

故障排查、产品对比、政策解读 — 不调工具，走 Milvus 检索 → Rerank → generate。

注意：Groundness（忠实度自证）已从线上移除，仅在离线评测脚本中保留。
线上实时质量监控靠 rerank top_score（语义分）+ citation_effective（硬数字引用校验）。
"""
from __future__ import annotations

import asyncio
import json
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

    async def run(self, state: AgentState) -> dict:
        from app.agent.nodes.retrieve import retrieve_node
        from app.agent.nodes.rerank import rerank_node
        from app.agent.nodes.generate import generate_node

        merged_trace: list[dict] = []
        for node_fn in (retrieve_node, rerank_node):
            upd = dict(await node_fn(state))
            merged_trace.extend(upd.pop("trace", []) or [])
            state.update(upd)

        # ★ M4 真流式改造（2026-12-15）：
        # knowledge_agent.run 保持调 generate_node（兼容现有测试 mock），
        # graph.py knowledge_agent 分支检测到 _pending_generate 后手动调 stream_generate_node
        # 走 LLM 原生 astream 逐 token yield，真正消除伪流式延迟。
        # 不破坏现有 generate_node / prepare_generation 的 monkeypatch 测试契约。
        result = dict(await generate_node(state))
        merged_trace.extend(result.pop("trace", []) or [])
        state.update(result)

        # Full chunks are returned only for evaluator runs, where they are
        # persisted as evidence and used to judge the answer against its context.
        if state.get("include_eval_evidence"):
            evidence = {
                "retrieved": state.get("retrieved_chunks") or [],
                "reranked": state.get("reranked_chunks") or [],
            }
            result["retrieval_evidence"] = json.loads(json.dumps(evidence, ensure_ascii=False, default=str))

        result["trace"] = merged_trace
        return result
