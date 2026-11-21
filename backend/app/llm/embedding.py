"""bge-large-zh Embedding 封装（方案 1.2，1024 维）。"""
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
        from FlagEmbedding import FlagModel  # type: ignore

        _model = FlagModel(settings.EMBEDDING_MODEL, use_fp16=True)
        return _model
    except Exception as e:  # noqa: BLE001
        logger.debug("Embedding 模型未加载: {}", e)
        return None


async def embed(texts: list[str]) -> list[list[float]]:
    """批量向量化。模型不可用时抛异常由上层降级。"""
    model = _get_model()
    if model is None:
        raise RuntimeError("Embedding 模型不可用")
    return model.encode(texts).tolist()
