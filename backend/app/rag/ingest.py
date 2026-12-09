"""文档摄入：解析 → 父子分块 → 父块写 MySQL / 子块向量化写 Milvus（方案 7.8）。

父块（上下文块）必写 MySQL `kb_chunk`，保证文档状态与可溯源；
子块（检索块）向量化后写 Milvus；任一存储失败都抛出异常，由持久任务重试，
避免文档在向量索引缺失时被错误标记为 ready。
"""
from __future__ import annotations

import asyncio
import uuid
from itertools import islice

from sqlalchemy import delete as _delete, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.milvus import delete_by_parent_ids
from app.core.milvus import insert_children
from app.llm.embedding import embed
from app.models.db.knowledge import KnowledgeChunk, KnowledgeDoc
from app.rag.chunking import chunk_children, chunk_parent, estimate_tokens

logger = get_logger(__name__)

def _child_batches(parent_pairs, batch_size: int):
    """Yield at most two batches at a time so large uploads stay memory-bounded.

    每条 child 信息：(child_id, child_text, child_index, parent_id, page, section, parent_text)
    parent_text = 父块全文（子块命中后直接用，免 MySQL JOIN）。
    """
    children = (
        (
            f"{parent_id}-c{child_index}",
            child_text,
            child_index,
            parent_id,
            page,
            section,
            parent_text,
        )
        for parent_id, parent_text, page, section in parent_pairs
        for child_index, child_text in enumerate(chunk_children(parent_text))
    )
    current = list(islice(children, batch_size))
    while current:
        following = list(islice(children, batch_size))
        yield current, not following
        current = following

async def ingest_document(doc_id: int, text: str | list[dict]) -> dict:
    """父子分块入库。返回 {parent_chunks, child_chunks, child_vectors_written}。"""
    if isinstance(text, str):
        segments = [{"text": text, "page": 0, "section": ""}]
    else:
        segments = text

    parent_pairs: list[tuple[str, str, int, str]] = []
    for segment in segments:
        segment_text = str(segment.get("text") or "").strip()
        if not segment_text:
            continue
        page = max(0, int(segment.get("page") or 0))
        section = str(segment.get("section") or "")[:255]
        for parent_text in chunk_parent(segment_text):
            parent_pairs.append(("", parent_text, page, section))

    if not parent_pairs:
        raise ValueError("文档无法生成有效分块")

    generation = uuid.uuid4().hex
    parent_pairs = [
        (f"{doc_id}-{generation}-p{i}", parent_text, page, section)
        for i, (_, parent_text, page, section) in enumerate(parent_pairs)
    ]
    async with AsyncSessionLocal() as db:
        old_parent_ids = list(
            await db.scalars(
                select(KnowledgeChunk.parent_id).where(KnowledgeChunk.doc_id == doc_id)
            )
        )
        doc_row = await db.scalar(select(KnowledgeDoc).where(KnowledgeDoc.id == doc_id))
        doc_name = doc_row.name if doc_row else ""
        doc_enabled = doc_row.enabled if doc_row else True

    batch_size = max(1, min(settings.EMBEDDING_BATCH_SIZE, settings.MILVUS_INSERT_BATCH_SIZE))
    child_total = 0
    child_written = 0
    try:
        for batch, is_last_batch in _child_batches(parent_pairs, batch_size):
            vectors = await embed([child[1] for child in batch])
            if len(vectors) != len(batch):
                raise RuntimeError("Embedding 返回的向量数量不完整")
            rows = [
                {
                    "id": child_id,
                    "vector": vector,
                    "parent_id": parent_id,
                    "doc_id": doc_id,
                    "content": parent_text,
                    "doc_name": doc_name,
                    "section": section,
                    "page": page,
                }
                for (
                    child_id, child_text, child_index, parent_id,
                    _page, section, parent_text,
                ), vector in zip(batch, vectors)
            ]
            written = await asyncio.to_thread(
                insert_children,
                rows,
                flush=is_last_batch,
            )
            child_total += len(batch)
            child_written += written
            if written != len(batch):
                raise RuntimeError(f"Milvus 仅写入 {child_written}/{child_total} 个子块")
        if child_total == 0:
            raise ValueError("文档无法生成有效检索分块")

 # --- MySQL 父块写入 ---
        async with AsyncSessionLocal() as db:
            async with db.begin():
                await db.execute(_delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id))
                for index, (parent_id, parent_text, page, section) in enumerate(parent_pairs):
                    db.add(
                        KnowledgeChunk(
                            doc_id=doc_id,
                            parent_id=parent_id,
                            content=parent_text,
                            section=section or f"父块 {index + 1}",
                            page=page,
                            token_count=estimate_tokens(parent_text),
                        )
                    )

 # --- ES 同步写入（失败不阻断主流程，ES 为可选增强） ---
        try:
            from app.core.es import bulk_index_parent_chunks, delete_by_parent_ids as es_delete

            es_chunks = [
                {
                    "parent_id": parent_id,
                    "doc_id": doc_id,
                    "doc": doc_name,
                    "section": section or f"父块 {idx + 1}",
                    "page": page,
                    "content": parent_text,
                    "enabled": doc_enabled,
                    "status": "ready",
                }
                for idx, (parent_id, parent_text, page, section) in enumerate(parent_pairs)
            ]
            es_written = await bulk_index_parent_chunks(es_chunks)
            logger.info("ES 索引同步完成 doc_id={} chunks_written={}", doc_id, es_written)
        except Exception as es_err:  # noqa: BLE001
            logger.warning("ES 索引同步失败（非致命）doc_id={}: {}", doc_id, es_err)

 # --- 旧索引清理（Milvus + ES） ---
        if old_parent_ids:
            try:
                await asyncio.to_thread(delete_by_parent_ids, old_parent_ids)
            except Exception as cleanup_error:  # noqa: BLE001
                logger.warning("旧 Milvus 索引清理失败 doc_id={}: {}", doc_id, cleanup_error)
            try:
                await es_delete(old_parent_ids)
            except Exception as cleanup_error:  # noqa: BLE001
                logger.debug("旧 ES 索引清理失败 doc_id={}: {}", doc_id, cleanup_error)
    except Exception:
        try:
            await asyncio.to_thread(delete_by_parent_ids, [p[0] for p in parent_pairs])
        except Exception as cleanup_error:  # noqa: BLE001
            logger.warning("清理失败的 Milvus 索引 doc_id={}: {}", doc_id, cleanup_error)
 # 尝试清理已写入的 ES 数据
        try:
            await es_delete([p[0] for p in parent_pairs])
        except Exception:  # noqa: BLE001
            pass
        raise

    logger.info(
        "文档 {} 摄入完成：父块 {} / 子块 {} / 向量写入 {}",
        doc_id,
        len(parent_pairs),
        child_total,
        child_written,
    )
    return {
        "doc_id": doc_id,
        "parent_chunks": len(parent_pairs),
        "child_chunks": child_total,
        "child_vectors_written": child_written,
    }

# ---------------------------------------------------------------------------
# MinerU 路径：PDF → MinerU 深度解析 → LLM Markdown 优化 → 标题树切父块 → 入库
# 对齐保险项目 app/rag/pipeline.py 的 ingest() 核心思路
# ---------------------------------------------------------------------------

async def ingest_document_mineru(doc_id: int, pdf_path: str) -> dict:
    """MinerU 深度解析 PDF 后入库（当前版本增强）。

    与 ingest_document() 的区别：
      - section 字段来自 MinerU 标题树路径（如 ["产品特性", "工作电压"]）
        而不是空字符串（pypdf 原生解析丢失了标题层级）
      - 父块粒度 = MinerU 标题树切分结果，更贴合章节边界
      - 子块语义上下文更丰富（标题路径拼到正文前）
    """
    from app.rag.mineru_parser import parse_pdf_with_mineru  # noqa: WPS433

    logger.info("MinerU 入库开始 doc_id={} pdf={}", doc_id, pdf_path)
    sections, raw_markdown = await parse_pdf_with_mineru(pdf_path)

 # 把 MinerU sections 转成 ingest_document 认识的 segments 格式
 # 关键点：每个 section 作为独立 segment → chunk_parent 不会跨 section 合并
    mineru_segments: list[dict] = []
    for section in sections:
        content = str(section.get("content") or "").strip()
        if not content:
            continue
        path = section.get("path") or []
        section_label = " / ".join(path) if path else ""
        mineru_segments.append({
            "text": content,
            "page": 0,
            "section": section_label[:255],
        })

    if not mineru_segments:
        raise ValueError(f"MinerU 切分后无有效 section（pdf={pdf_path}）")

    logger.info(
        "MinerU 标题树切分结果 doc_id={} section_count={}",
        doc_id, len(mineru_segments),
    )

 # 复用原生入库逻辑（Milvus embedding + MySQL 父块 + ES 同步 + 旧索引清理）
    result = await ingest_document(doc_id, mineru_segments)
    result["parser"] = "mineru"
    result["sections_detected"] = len(mineru_segments)
    return result
