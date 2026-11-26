"""Milvus 向量检索：子块相似度召回 → 聚父块。

扩展版 Milvus schema 直接存 content/doc_name/section/page，
search_children 返回后**无需 MySQL 回查**，vector_search 耗时从 ~17s 降至 ~1-2s。
"""
from __future__ import annotations

import asyncio

from app.core.logging import get_logger

logger = get_logger(__name__)
VECTOR_SEARCH_TIMEOUT_SECONDS = 10.0


async def vector_search(query: str, top_k: int = 20, doc_ids: list[int] | None = None) -> list[dict]:
    from app.core.milvus import search_children
    from app.llm.embedding import embed

    vec = (await embed([query]))[0]
    hits = await asyncio.wait_for(
        asyncio.to_thread(search_children, vec, top_k=top_k, doc_ids=doc_ids),
        timeout=VECTOR_SEARCH_TIMEOUT_SECONDS,
    )
    if not hits:
        return []

    # 聚父块：同一父块的多个子块命中只保留最高分
    best: dict[str, dict] = {}
    for h in hits:
        pid = h.get("parent_id") or ""
        if not pid:
            continue
        if pid not in best or (h.get("score") or 0) > (best[pid].get("score") or 0):
            best[pid] = h

    results: list[dict] = []
    for pid, h in best.items():
        content = h.get("content") or ""
        if not content.strip():
            # Milvus 也没 content → 跳过（schema 迁移期间不会出现）
            continue
        results.append(
            {
                "id": pid,
                "parent_id": pid,
                "doc_id": h.get("doc_id"),
                "doc": h.get("doc_name") or "",
                "section": h.get("section") or "",
                "page": h.get("page") or 0,
                "content": content,
                "score": float(h.get("score") or 0.0),
            }
        )
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]
