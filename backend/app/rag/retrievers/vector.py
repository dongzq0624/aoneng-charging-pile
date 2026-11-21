"""Milvus 向量检索（方案 7.3）。"""
from __future__ import annotations


async def vector_search(query: str, top_k: int = 20) -> list[dict]:
    """bge-large-zh 向量相似度召回。Milvus 不可用时抛异常由上层降级。"""
    from app.core.milvus import ensure_milvus, get_collection
    from app.llm.embedding import embed

    if not ensure_milvus():
        raise RuntimeError("Milvus 不可用")
    coll = get_collection()
    vec = await embed([query])
    # TODO: coll.search(vec, "vector", param, limit=top_k, output_fields=[...])
    _ = coll  # 占位，避免未使用告警
    _ = vec
    return []
