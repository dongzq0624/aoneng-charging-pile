"""Elasticsearch BM25 关键词检索（方案 7.3）。"""
from __future__ import annotations


async def bm25_search(query: str, top_k: int = 20) -> list[dict]:
    """BM25 召回，对故障码/型号/SKU/条款号等精确词效果好。ES 不可用时抛异常由上层降级。"""
    from app.core.es import get_es

    es = get_es()
    if es is None:
        raise RuntimeError("Elasticsearch 不可用")
    # TODO: await es.search(index=..., query={"match": {"content": query}}, size=top_k)
    return []
