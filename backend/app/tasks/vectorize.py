"""文档分块向量化任务（异步，不阻塞 SSE 会话）。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.tasks.worker import task

logger = get_logger(__name__)


@task
def vectorize_document(doc_id: int, file_path: str) -> dict:
    """解析文档 → 父子分块 → 向量化 → 入库。"""
    # TODO: 读取 MinIO 文件 → LlamaParse/OCR 解析 → rag.ingest.ingest_document
    logger.info("向量化任务入队: doc_id={}", doc_id)
    return {"doc_id": doc_id, "status": "queued"}
