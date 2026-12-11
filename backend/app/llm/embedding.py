"""bge-large-zh Embedding 封装（方案 1.2，1024 维）。"""
from __future__ import annotations

import asyncio
import os
import threading
import time

# 国内访问 HuggingFace 默认走镜像，确保模型可下载（在加载 FlagEmbedding 前设置）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_model = None
_model_lock = threading.Lock()
_encode_semaphore = asyncio.Semaphore(settings.EMBEDDING_MAX_CONCURRENCY)
EMBEDDING_LOAD_TIMEOUT_SECONDS = 180.0  # bge-m3 2.2GB CPU 首次加载 ~68s，留足余量
EMBEDDING_ENCODE_TIMEOUT_SECONDS = settings.EMBEDDING_ENCODE_TIMEOUT_SECONDS


def _get_model():
    """加载/返回 FlagModel 单例（线程安全，供 asyncio.to_thread 调用）。"""
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from pathlib import Path

            from FlagEmbedding import FlagModel  # type: ignore

            # 优先本地模型目录（ModelScope 下载），不存在则回退到 HuggingFace repo id
            model_path = settings.EMBEDDING_MODEL
            local = Path(model_path)
            if not (local.exists() and (local / "config.json").exists()):
                model_path = settings.EMBEDDING_MODEL_HF
            _model = FlagModel(model_path, use_fp16=False)  # CPU 上 fp32 比 fp16 快
            logger.info("Embedding 模型已加载: {}", model_path)
        except Exception as e:  # noqa: BLE001
            logger.warning("Embedding 模型加载失败: {}", e)
    return _model


async def embed(texts: list[str]) -> list[list[float]]:
    """批量向量化。模型加载与 encode 均放到线程池，避免阻塞事件循环。"""
    started_at = time.perf_counter()
    try:
        model = await asyncio.wait_for(
            asyncio.to_thread(_get_model), timeout=EMBEDDING_LOAD_TIMEOUT_SECONDS
        )
    except TimeoutError as exc:
        logger.warning(
            "Embedding 模型加载超时 elapsed_ms={} timeout_seconds={}",
            round((time.perf_counter() - started_at) * 1000, 2),
            EMBEDDING_LOAD_TIMEOUT_SECONDS,
        )
        raise RuntimeError("Embedding 模型加载超时") from exc
    if model is None:
        raise RuntimeError("Embedding 模型不可用")
    await _encode_semaphore.acquire()
    encode_task = asyncio.create_task(asyncio.to_thread(lambda: model.encode(texts).tolist()))
    try:
        # Shield the worker thread: wait_for cancellation cannot stop native
        # inference, so keep the concurrency slot until the thread really exits.
        result = await asyncio.wait_for(
            asyncio.shield(encode_task), timeout=EMBEDDING_ENCODE_TIMEOUT_SECONDS
        )
    except BaseException as exc:
        if encode_task.done():
            _encode_semaphore.release()
        else:
            encode_task.add_done_callback(lambda _: _encode_semaphore.release())
        if not isinstance(exc, TimeoutError):
            raise
        logger.warning(
            "Embedding 向量化超时 timeout_seconds={}", EMBEDDING_ENCODE_TIMEOUT_SECONDS
        )
        raise RuntimeError("Embedding 向量化超时") from exc
    else:
        _encode_semaphore.release()
    logger.info("Embedding 完成 elapsed_ms={}", round((time.perf_counter() - started_at) * 1000, 2))
    return result
