"""Small deterministic retrieval metric helpers."""
from __future__ import annotations

import math


def hit_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int = 5) -> float:
    """Whether any relevant item occurs in the first k results."""
    return float(bool(set(retrieved_ids[:k]) & set(relevant_ids)))


def recall_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int = 5) -> float:
    """Fraction of all labeled relevant items found in the first k results."""
    relevant = set(relevant_ids)
    return len(set(retrieved_ids[:k]) & relevant) / len(relevant) if relevant else 0.0


def precision_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int = 5) -> float:
    """Fraction of the first k retrieved items that are relevant."""
    top = retrieved_ids[:k]
    return len(set(top) & set(relevant_ids)) / len(top) if top else 0.0


def mrr(retrieved_ids: list[str], relevant_ids: list[str]) -> float:
    rel = set(relevant_ids)
    for i, rid in enumerate(retrieved_ids, start=1):
        if rid in rel:
            return 1.0 / i
    return 0.0


def ndcg(retrieved_ids: list[str], relevant_ids: list[str], k: int = 5) -> float:
    rel = set(relevant_ids)
    dcg = sum(1.0 / math.log2(i + 2) for i, rid in enumerate(retrieved_ids[:k]) if rid in rel)
    ideal_count = min(len(rel), k)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(ideal_count))
    return dcg / ideal if ideal else 0.0
