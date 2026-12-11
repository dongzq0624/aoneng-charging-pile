#!/usr/bin/env python3
"""全量重嵌入脚本（bge-m3 换模型后用）。

流程：
  1. 从 MySQL 读全部 KnowledgeChunk（父块）+ join KnowledgeDoc 拿 doc_name
  2. 用新 Embedding 模型批量 encode content
  3. Milvus delete_by_parent_ids 全量清旧向量
  4. Milvus insert_children 插新向量

使用：
  cd backend
  .\.venv\Scripts\python.exe -m scripts.reembed_all
"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

# 确保 scripts/ 能 import 项目模块
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.milvus import (
    delete_by_parent_ids,
    ensure_collection,
    insert_children,
    get_client,
)
from app.core.database import async_session
from app.models.db.knowledge import KnowledgeChunk, KnowledgeDoc
from sqlalchemy import select
from sqlalchemy.orm import selectinload


async def _load_chunks() -> list[dict]:
    """从 MySQL 读全部父块 + join 文档名。"""
    async with async_session() as db:
        # chunk → doc 关系
        stmt = (
            select(KnowledgeChunk, KnowledgeDoc.name.label("doc_name"))
            .outerjoin(KnowledgeDoc, KnowledgeDoc.id == KnowledgeChunk.doc_id)
            .order_by(KnowledgeChunk.doc_id, KnowledgeChunk.parent_id)
        )
        rows = (await db.execute(stmt)).all()

    results = []
    for chunk, doc_name in rows:
        results.append(
            {
                "chunk_id": chunk.id,
                "parent_id": chunk.parent_id,
                "doc_id": chunk.doc_id,
                "doc_name": doc_name or "",
                "section": chunk.section or "",
                "page": getattr(chunk, "page", 0) or 0,
                "content": chunk.content or "",
            }
        )
    return results


async def main() -> None:
    print("=" * 60)
    print("  RAG 知识库全量重嵌入（模型 → bge-m3）")
    print("=" * 60)
    print(f"Embedding 模型: {settings.EMBEDDING_MODEL}")
    print(f"本地路径存在: {Path(settings.EMBEDDING_MODEL).exists()}")
    print(f"向量维度: {settings.ALIYUN_EMBED_DIMENSIONS}")

    # 1) 加载 chunks
    t0 = time.perf_counter()
    chunks = await _load_chunks()
    print(f"\n[1/4] MySQL 加载父块数: {len(chunks)} 条  耗时: {time.perf_counter() - t0:.2f}s")
    if not chunks:
        print("知识库为空，跳过。")
        return

    # 2) embed 所有 content（分批）
    from app.llm.embedding import embed

    BATCH = 16
    contents = [c["content"] for c in chunks]
    vectors: list[list[float]] = []
    t1 = time.perf_counter()
    for i in range(0, len(contents), BATCH):
        batch = contents[i : i + BATCH]
        emb = await embed(batch)
        vectors.extend(emb)
        done = min(i + BATCH, len(contents))
        print(f"  embed {done}/{len(contents)} ... 累计 {time.perf_counter() - t1:.1f}s")
    print(f"[2/4] Embedding 完成 耗时: {time.perf_counter() - t1:.2f}s")

    # 3) 组装 Milvus rows
    rows = []
    for c, vec in zip(chunks, vectors):
        rows.append(
            {
                "id": c["parent_id"],  # Milvus 主键用 parent_id（VARCHAR）
                "vector": vec,
                "parent_id": c["parent_id"],
                "doc_id": c["doc_id"],
                "content": c["content"],
                "doc_name": c["doc_name"],
                "section": c["section"],
                "page": c["page"],
            }
        )

    # 4) Milvus 清旧向量 + 插新向量
    milvus_ok = ensure_collection()
    if not milvus_ok:
        print("[ERROR] Milvus collection 不可用，退出。")
        return

    parent_ids = [c["parent_id"] for c in chunks]
    t2 = time.perf_counter()
    delete_by_parent_ids(parent_ids)
    print(f"[3/4] Milvus 清旧向量 {len(parent_ids)} 条  耗时: {time.perf_counter() - t2:.2f}s")

    t3 = time.perf_counter()
    # 分批 insert（Milvus 大批量一次插会超时）
    INSERT_BATCH = 500
    for i in range(0, len(rows), INSERT_BATCH):
        n = insert_children(rows[i : i + INSERT_BATCH], flush=False)
        print(f"  insert {min(i + INSERT_BATCH, len(rows))}/{len(rows)} ({n} rows)")
    # 最后 flush 一次
    client = get_client()
    if client:
        client.flush(collection_name=settings.MILVUS_COLLECTION)
    print(f"[4/4] Milvus 插新向量 耗时: {time.perf_counter() - t3:.2f}s")

    print(f"\n✅ 全部完成！总耗时: {time.perf_counter() - t0:.2f}s")
    print(f"   向量数: {len(rows)}")


if __name__ == "__main__":
    asyncio.run(main())
