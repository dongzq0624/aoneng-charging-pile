"""bge-reranker-large 重排序封装（方案 7.4）。"""
from __future__ import annotations

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_model = None


def _get_model():
    global _model
    if _model is not None:
        return _model
    try:
        from FlagEmbedding import FlagReranker  # type: ignore

        _model = FlagReranker(settings.RERANKER_MODEL, use_fp16=True)
        return _model
    except Exception as e:  # noqa: BLE001
        logger.debug("Reranker 模型未加载: {}", e)
        return None


async def rerank(query: str, chunks: list[dict], top_k: int = 5) -> list[dict]:
    model = _get_model()
    if model is None or not chunks:
        # 降级：保持原顺序（mock 分数）
        return chunks[:top_k]
    pairs = [[query, c.get("content", "")] for c in chunks]
    scores = model.compute_score(pairs, normalize=True)
    for c, s in zip(chunks, scores):
        c["score"] = float(s)
    chunks.sort(key=lambda x: x["score"], reverse=True)
    return chunks[:top_k]
