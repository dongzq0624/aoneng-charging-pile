"""LangChain BaseRetriever 适配层 — 把自研 Milvus + BM25 RRF 管线封装成标准 Retriever。

设计原则：
1. 零侵入现有 rag/pipeline.py — 内部直接调 pipeline.retrieve()
2. 实现 langchain_core.retrievers.BaseRetriever 抽象
3. LangSmith / LangChain Runnable 能自动 trace 召回过程

用法：
    from app.agent.services.milvus_retriever import MilvusRRFRetriever
    retriever = MilvusRRFRetriever(top_k=8, rrf_alpha=0.5)
    docs = await retriever.ainvoke("直流640kW充电桩")
 # 返回 list[Document] — LangChain 标准 Document 对象
"""
from __future__ import annotations

from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

class MilvusRRFRetriever(BaseRetriever):
    """封装现有 RAG 管线（Milvus 向量 + ES BM25 + RRF 融合）。

    替换当前 retrieve_node 里自写的 PyMilvus + ES 调用，
    让 LangSmith trace 整个召回链路。
    """

    top_k: int = 8
    """最终返回多少个 chunk"""

    vector_k: int = 20
    """向量召回候选数（RRF 前）"""

    bm25_k: int = 20
    """BM25 召回候选数（RRF 前）"""

    rrf_alpha: float = 0.5
    """RRF 融合权重"""

    def _get_relevant_documents(self, query: str, **kwargs: Any) -> list[Document]:
        """同步版本 — 简单转异步。"""
        import asyncio
        return asyncio.run(self._aget_relevant_documents(query, **kwargs))

    async def _aget_relevant_documents(self, query: str, **kwargs: Any) -> list[Document]:
        """异步版本 — 调现有 pipeline.retrieve()。"""
        from app.rag.pipeline import retrieve as rag_retrieve

        candidates = await rag_retrieve(
            query=query,
            top_k=self.vector_k,
        )

 # pipeline.retrieve 返回 list[dict]，每个 dict 有 content/doc/section 等字段
        documents: list[Document] = []
        for c in (candidates or [])[: self.top_k]:
            content = c.get("content", "") or c.get("text", "")
            metadata = {
                k: v for k, v in c.items() if k not in ("content", "text")
            }
            documents.append(Document(page_content=content, metadata=metadata))

        return documents
