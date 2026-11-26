"""Embedding 封装：阿里云百炼（API，推荐）+ 本地 FlagModel（离线兜底）双后端。

provider = auto（默认）时，配置了 DASHSCOPE_API_KEY 自动走阿里云；否则回退本地模型。
本地模型在纯 CPU 机器上推理极慢（bge-large 约 5~6s/条），仅作离线兜底。

对外接口：
    embed(texts: list[str]) -> list[list[float]]   # 入库与检索共用
    warmup() -> None                               # 启动预热
    _get_model()                                   # 兼容旧调用，仅本地模式有效
"""
from __future__ import annotations

import asyncio
import os
import threading
import time
from typing import List, Optional

# 国内访问 HuggingFace 默认走镜像，确保模型可下载（在加载 FlagEmbedding 前设置）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


# ============================================================
# 后端选择
# ============================================================
def _use_aliyun() -> bool:
    prov = (settings.EMBEDDING_PROVIDER or "auto").lower()
    if prov == "aliyun":
        return True
    if prov == "local":
        return False
    # auto：有 key 则用阿里云
    return bool(settings.DASHSCOPE_API_KEY)


# ============================================================
# 本地 FlagModel 后端（离线兜底）
# ============================================================
_model: Optional[object] = None
_model_lock = threading.Lock()
_local_encode_semaphore = asyncio.Semaphore(settings.EMBEDDING_MAX_CONCURRENCY)
LOCAL_LOAD_TIMEOUT_SECONDS = 65.0
LOCAL_ENCODE_TIMEOUT_SECONDS = settings.EMBEDDING_ENCODE_TIMEOUT_SECONDS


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

            model_path = settings.EMBEDDING_MODEL
            local = Path(model_path)
            if not (local.exists() and (local / "config.json").exists()):
                model_path = settings.EMBEDDING_MODEL_HF
            _model = FlagModel(model_path, use_fp16=True)
            logger.info("Embedding 模型已加载: {}", model_path)
        except Exception as e:  # noqa: BLE001
            logger.warning("Embedding 模型加载失败: {}", e)
    return _model


async def _embed_local(texts: List[str]) -> List[List[float]]:
    started_at = time.perf_counter()
    try:
        model = await asyncio.wait_for(
            asyncio.to_thread(_get_model), timeout=LOCAL_LOAD_TIMEOUT_SECONDS
        )
    except TimeoutError as exc:
        logger.warning(
            "Embedding 模型加载超时 elapsed_ms={} timeout_seconds={}",
            round((time.perf_counter() - started_at) * 1000, 2),
            LOCAL_LOAD_TIMEOUT_SECONDS,
        )
        raise RuntimeError("Embedding 模型加载超时") from exc
    if model is None:
        raise RuntimeError("Embedding 模型不可用")
    await _local_encode_semaphore.acquire()
    encode_task = asyncio.create_task(asyncio.to_thread(lambda: model.encode(texts).tolist()))
    try:
        # Shield the worker thread: wait_for cancellation cannot stop native
        # inference, so keep the concurrency slot until the thread really exits.
        result = await asyncio.wait_for(
            asyncio.shield(encode_task), timeout=LOCAL_ENCODE_TIMEOUT_SECONDS
        )
    except BaseException as exc:
        if encode_task.done():
            _local_encode_semaphore.release()
        else:
            encode_task.add_done_callback(lambda _: _local_encode_semaphore.release())
        if not isinstance(exc, TimeoutError):
            raise
        logger.warning(
            "Embedding 向量化超时 timeout_seconds={}", LOCAL_ENCODE_TIMEOUT_SECONDS
        )
        raise RuntimeError("Embedding 向量化超时") from exc
    else:
        _local_encode_semaphore.release()
    logger.info(
        "Embedding(local) 完成 n={} elapsed_ms={}",
        len(texts),
        round((time.perf_counter() - started_at) * 1000, 2),
    )
    return result


# ============================================================
# 阿里云百炼后端（OpenAI 兼容接口）
# ============================================================
_aliyun_client: Optional[object] = None
_aliyun_client_lock = threading.Lock()
_aliyun_semaphore = asyncio.Semaphore(settings.EMBEDDING_MAX_CONCURRENCY)


def _get_aliyun_client():
    global _aliyun_client
    if _aliyun_client is not None:
        return _aliyun_client
    with _aliyun_client_lock:
        if _aliyun_client is not None:
            return _aliyun_client
        try:
            from openai import AsyncOpenAI

            _aliyun_client = AsyncOpenAI(
                api_key=settings.DASHSCOPE_API_KEY,
                base_url=settings.DASHSCOPE_BASE_URL,
                timeout=settings.EMBEDDING_API_TIMEOUT_SECONDS,
                max_retries=0,  # 自行控制重试与退避
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("阿里云 Embedding 客户端初始化失败: {}", e)
    return _aliyun_client


async def _embed_aliyun_batch(batch: List[str]) -> List[List[float]]:
    client = _get_aliyun_client()
    if client is None:
        raise RuntimeError("阿里云 Embedding 客户端不可用")
    last_exc: Optional[BaseException] = None
    for attempt in range(settings.EMBEDDING_API_MAX_RETRIES + 1):
        try:
            resp = await asyncio.wait_for(
                client.embeddings.create(
                    model=settings.ALIYUN_EMBED_MODEL,
                    input=batch,
                    dimensions=settings.ALIYUN_EMBED_DIMENSIONS,
                ),
                timeout=settings.EMBEDDING_API_TIMEOUT_SECONDS,
            )
            data = sorted(resp.data, key=lambda x: x.index)
            return [list(d.embedding) for d in data]
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < settings.EMBEDDING_API_MAX_RETRIES:
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
            logger.warning(
                "阿里云 Embedding 调用失败 model={} n={} error_type={} err={}",
                settings.ALIYUN_EMBED_MODEL,
                len(batch),
                type(exc).__name__,
                exc,
            )
            raise
    raise RuntimeError("阿里云 Embedding 调用失败") from last_exc


async def _embed_aliyun(texts: List[str]) -> List[List[float]]:
    """自动按最大行数分批 + 受控并发调用阿里云，合并时保持输入顺序。"""
    if not texts:
        return []
    batch_size = max(1, settings.ALIYUN_EMBED_MAX_BATCH)
    batches = [texts[i : i + batch_size] for i in range(0, len(texts), batch_size)]
    results: List[Optional[List[List[float]]]] = [None] * len(batches)

    async def _run(idx: int, batch: List[str]) -> None:
        async with _aliyun_semaphore:
            results[idx] = await _embed_aliyun_batch(batch)

    await asyncio.gather(*(_run(i, b) for i, b in enumerate(batches)))
    out: List[List[float]] = []
    for r in results:
        if r is None:
            raise RuntimeError("阿里云 Embedding 存在未完成批次")
        out.extend(r)
    if len(out) != len(texts):
        raise RuntimeError(
            f"阿里云 Embedding 返回数量不匹配: 请求 {len(texts)} 条, 返回 {len(out)} 条"
        )
    return out


# ============================================================
# 统一入口
# ============================================================
async def embed(texts: List[str]) -> List[List[float]]:
    """批量向量化。auto 模式下有阿里云 key 走 API，否则走本地模型。"""
    if _use_aliyun():
        return await _embed_aliyun(texts)
    return await _embed_local(texts)


async def warmup() -> None:
    """启动预热：阿里云模式仅初始化客户端（无需加载本地大模型）；本地模式后台加载模型。"""
    if _use_aliyun():
        client = _get_aliyun_client()
        logger.info(
            "Embedding 预热完成(阿里云) model={} dimensions={} client_ok={}",
            settings.ALIYUN_EMBED_MODEL,
            settings.ALIYUN_EMBED_DIMENSIONS,
            client is not None,
        )
        return
    try:
        await asyncio.to_thread(_get_model)
    except Exception as e:  # noqa: BLE001
        logger.debug("Embedding 预热失败: {}", e)
