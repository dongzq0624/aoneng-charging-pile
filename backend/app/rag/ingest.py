"""文档摄入：解析 → 父子分块 → 向量化 → 入库（方案 7.8，异步任务调用）。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.rag.chunking import chunk_children, chunk_parent

logger = get_logger(__name__)


async def ingest_document(doc_id: int, text: str) -> dict:
    """将文档文本摄入：父块存 MySQL，子块向量化存 Milvus。"""
    parents = chunk_parent(text)
    total_chunks = 0
    for parent in parents:
        children = chunk_children(parent)
        # TODO: 父块写入 kb_chunk 表；子块 embedding 后写入 Milvus（绑定 parent_id）
        # from app.core.milvus import get_collection
        # from app.llm.embedding import embed
        total_chunks += len(children)
    logger.info("文档 {} 摄入完成，父块 {} / 子块 {}", doc_id, len(parents), total_chunks)
    return {"doc_id": doc_id, "parent_chunks": len(parents), "child_chunks": total_chunks}
