"""RRF 融合去重（方案 7.3）。"""
from __future__ import annotations

from typing import Any


def rrf_fuse(*ranked_lists: list[dict[str, Any]], k: int = 60) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion：合并多路召回并去重。"""
    scores: dict[str, float] = {}
    cache: dict[str, dict[str, Any]] = {}
    for lst in ranked_lists:
        for rank, item in enumerate(lst):
            cid = str(item.get("id") or id(item))
            scores[cid] = scores.get(cid, 0) + 1.0 / (k + rank + 1)
            cache.setdefault(cid, item)
    merged = [
        {**cache[cid], "rrf_score": round(scores[cid], 6)}
        for cid in sorted(scores, key=scores.get, reverse=True)
    ]
    return merged
