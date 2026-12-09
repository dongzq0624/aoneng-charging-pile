"""Knowledge Agent — 通用 RAG 知识问答。

故障排查、产品对比、政策解读 — 不调工具，走 Milvus 检索 → Rerank → groundedness → generate。
"""
from __future__ import annotations

from app.agent.agents import SubAgent
from app.agent.state import AgentState

KNOWLEDGE_PROMPT = """你是奥能电源的**知识库问答助手**。
基于检索到的知识库内容回答用户问题。如果检索不到相关内容，诚实告知。
回答时要引用来源文档。"""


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
        from app.agent.nodes.groundedness import groundedness_node
        from app.agent.nodes.generate import generate_node

        state.update(await retrieve_node(state))
        state.update(await rerank_node(state))
        state.update(await groundedness_node(state))
        return await generate_node(state)
