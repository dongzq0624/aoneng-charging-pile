"""RRF 融合去重 + 加权支持。

核心改动（P1 优化）：
- 原始 RRF 对所有 rank 一视同仁，只看排名不看分数值。
- 加权 RRF 允许给不同召回路设置权重（默认 Milvus 向量路权重 2.0，BM25 路 1.0）。
- 为什么加权：Milvus COSINE 相似度是真正的语义匹配分数，ES BM25 是关键词匹配，
  rerank API 不可用时（降级到原召回序），加权能让最终结果偏向语义匹配路。

公式：score = Σ weight_i / (k + rank_i + 1)
"""
from __future__ import annotations

from typing import Any


def rrf_fuse(
    *ranked_lists: list[dict[str, Any]],
    k: int = 60,
    weights: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion：合并多路召回并去重。

    Args:
        *ranked_lists: 多路召回结果，每路是 dict 列表。
        k: RRF 常数（默认 60，经验值）。
        weights: 每路的权重。None 时：第 1 路 2.0（Milvus 向量），其余 1.0（BM25）。
    """
    if not ranked_lists:
        return []

    # 默认加权：Milvus 向量路（第 1 路）权重 × 2
    if weights is None:
        weights = [2.0] + [1.0] * (len(ranked_lists) - 1)
    elif len(weights) != len(ranked_lists):
        # 权重数不匹配 → 回退等权
        weights = [1.0] * len(ranked_lists)

    scores: dict[str, float] = {}
    cache: dict[str, dict[str, Any]] = {}
    for lst, w in zip(ranked_lists, weights):
        for rank, item in enumerate(lst):
            cid = str(item.get("id") or id(item))
            scores[cid] = scores.get(cid, 0) + w / (k + rank + 1)
            cache.setdefault(cid, item)

    merged = [
        {**cache[cid], "rrf_score": round(scores[cid], 6)}
        for cid in sorted(scores, key=scores.get, reverse=True)
    ]
    return merged
