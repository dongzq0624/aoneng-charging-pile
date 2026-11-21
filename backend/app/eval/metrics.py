"""检索与生成评估指标：Hit@K / MRR / NDCG / RAGAS（方案 10.1）。"""
from __future__ import annotations


def hit_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int = 5) -> float:
    top = retrieved_ids[:k]
    return 1.0 if any(r in top for r in relevant_ids) else 0.0


def mrr(retrieved_ids: list[str], relevant_ids: list[str]) -> float:
    rel = set(relevant_ids)
    for i, rid in enumerate(retrieved_ids, start=1):
        if rid in rel:
            return 1.0 / i
    return 0.0


def ndcg(retrieved_ids: list[str], relevant_ids: list[str], k: int = 5) -> float:
    import math

    rel_set = set(relevant_ids)
    dcg = 0.0
    for i, rid in enumerate(retrieved_ids[:k], start=1):
        if rid in rel_set:
            dcg += 1.0 / math.log2(i + 1)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(relevant_ids), k) + 1))
    return dcg / ideal if ideal else 0.0
