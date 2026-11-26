"""Langfuse v5 全链路追踪集成层（可选，缺失时优雅降级）。

v5 核心变化（v3→v5 API 完全重构）:
  - 没有 lf.trace()，用 lf.create_trace_id(seed=...) 手动生成
  - 没有 lf.span()/lf.generation()，统一用 lf.start_observation(...)
  - 所有 observation 必须传 trace_context={'trace_id': str, 'observation_id': str}
    才能正确归组到同一个 trace 下
  - observation 用 start_as_current_observation 设为"当前 observation"
  - .update() 更新 metadata/output，.end() 结束（无参数）

设计：
  - 用 asyncio contextvar 传递当前 trace_id，observe() 自动带入 trace_context
  - 未启用 / 未安装时所有 context manager 都是 no-op
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator, Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_langfuse = None

# asyncio contextvar：当前请求的 Langfuse trace_id（嵌套调用自动继承）
_current_trace_id: ContextVar[str | None] = ContextVar("current_trace_id", default=None)
_current_observation_id: ContextVar[str | None] = ContextVar("current_observation_id", default=None)

_OBSERVATION_TYPES = {
    "chain": "chain",
    "agent": "agent",
    "retriever": "retriever",
    "generation": "generation",
    "embedding": "embedding",
    "span": "span",
    "eval": "evaluator",
    "tool": "tool",
}


def init_observability() -> None:
    """应用启动时初始化 Langfuse 客户端。"""
    global _langfuse
    if not settings.LANGFUSE_ENABLED:
        logger.info("Langfuse 追踪未启用 (LANGFUSE_ENABLED=false)")
        return
    if not settings.LANGFUSE_PUBLIC_KEY or not settings.LANGFUSE_SECRET_KEY:
        logger.warning("Langfuse 已启用但缺少 PUBLIC_KEY/SECRET_KEY，跳过初始化")
        return
    try:
        from langfuse import Langfuse  # type: ignore

        _langfuse = Langfuse(
            host=settings.LANGFUSE_HOST,
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
        )
        logger.info("Langfuse v5 已初始化 host={}", settings.LANGFUSE_HOST)
    except Exception as e:  # noqa: BLE001
        logger.warning("Langfuse 初始化失败（降级为无追踪）: {}", e)
        _langfuse = None


def get_langfuse():
    return _langfuse


def get_current_trace_id() -> str | None:
    """返回当前请求的 Langfuse trace_id（如果已初始化）。"""
    return _current_trace_id.get()


def _is_ready() -> bool:
    return _langfuse is not None


def _trace_context() -> dict:
    """构造当前调用链的 trace_context（v5 要求传 dict）。"""
    return {
        "trace_id": _current_trace_id.get() or "",
        "observation_id": _current_observation_id.get() or "",
    }


# --------------------------------------------------------------------------- #
# 对话入口：创建一个 trace（RAG 对话的根）
# --------------------------------------------------------------------------- #

@contextmanager
def conversation_trace(
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> Iterator[str | None]:
    """对话入口的 trace context manager。

    用法：
        with conversation_trace(session_id="sess-123", user_id="admin"):
            await pipeline.retrieve(query)
            await llm.chat(messages)

    会自动在整个 asyncio 调用链里传递 trace_id，
    后续所有 observe() 都会挂到这个 trace 下。
    """
    if not _is_ready():
        yield None
        return
    lf = _langfuse
    try:
        trace_id = lf.create_trace_id(seed=session_id)
    except Exception as e:  # noqa: BLE001
        logger.debug("Langfuse create_trace_id 失败: {}", e)
        yield None
        return

    prev = _current_trace_id.set(trace_id)
    try:
        # 创建根 chain observation（as_type='chain'）
        root_ctx = lf.start_observation(
            trace_context={"trace_id": trace_id, "observation_id": ""},
            name="rag_conversation",
            as_type="chain",
            metadata={
                **(metadata or {}),
                **({"session_id": session_id} if session_id else {}),
                **({"user_id": user_id} if user_id else {}),
            },
        )
        # 把根 observation_id 设为当前
        try:
            root_obs_id = getattr(root_ctx, "_observation_id", None)
            if root_obs_id:
                _current_observation_id.set(root_obs_id)
        except Exception:
            pass

        # 触发一次 flush 确保 trace 元数据尽快上报
        try:
            lf.flush()
        except Exception:
            pass

        yield trace_id

        try:
            root_ctx.end()
        except Exception:
            pass
    finally:
        _current_trace_id.reset(prev)


# --------------------------------------------------------------------------- #
# 通用 observation context manager（自动绑定当前 trace）
# --------------------------------------------------------------------------- #

@contextmanager
def observe(
    name: str,
    *,
    as_type: str = "span",
    input_val: Any = None,
    metadata: Optional[dict] = None,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Iterator[Any]:
    """通用 observation context manager。自动绑定 conversation trace。

    如果外层没有 conversation_trace，会单独创建一个 trace（兜底）。
    """
    if not _is_ready():
        yield _NoOpObservation()
        return
    lf = _langfuse

    # 如果没有外层 trace，先创建一个
    if _current_trace_id.get() is None:
        try:
            trace_id = lf.create_trace_id()
            _current_trace_id.set(trace_id)
        except Exception as e:  # noqa: BLE001
            logger.debug("Langfuse create_trace_id 兜底失败: {}", e)
            yield _NoOpObservation()
            return

    trace_ctx = _trace_context()
    try:
        obs = lf.start_observation(
            trace_context=trace_ctx,
            name=name,
            as_type=_OBSERVATION_TYPES.get(as_type, "span"),
            input=input_val,
            metadata={
                **(metadata or {}),
                **({"session_id": session_id} if session_id else {}),
                **({"user_id": user_id} if user_id else {}),
            },
        )
    except Exception as e:  # noqa: BLE001
        logger.debug("Langfuse start_observation 失败 name={}: {}", name, e)
        yield _NoOpObservation()
        return

    # 嵌套：把当前 observation_id 传给子 observation
    prev_obs_id = _current_observation_id.get()
    try:
        new_obs_id = getattr(obs, "_observation_id", None)
        if new_obs_id:
            _current_observation_id.set(new_obs_id)
    except Exception:
        pass

    try:
        yield _ObservationWrapper(obs)
    except Exception:
        raise
    finally:
        try:
            obs.end()
        except Exception:
            pass
        if prev_obs_id is not None:
            _current_observation_id.set(prev_obs_id)


# 便捷别名
def observe_chain(name: str, **kw):
    return observe(name, as_type="chain", **kw)

def observe_retriever(name: str, **kw):
    return observe(name, as_type="retriever", **kw)

def observe_generation(name: str, **kw):
    return observe(name, as_type="generation", **kw)

def observe_agent(name: str, **kw):
    return observe(name, as_type="agent", **kw)


# --------------------------------------------------------------------------- #
# 辅助：更新当前 generation / span
# --------------------------------------------------------------------------- #

def record_generation_end(
    output: str = "",
    usage: Optional[dict] = None,
    metadata: Optional[dict] = None,
    model: Optional[str] = None,
) -> None:
    if not _is_ready():
        return
    try:
        _langfuse.update_current_generation(
            output=output or "",
            usage_details=usage or {},
            metadata=metadata or {},
            model=model,
        )
    except Exception as e:  # noqa: BLE001
        logger.debug("Langfuse record_generation_end 失败: {}", e)


def record_span_end(
    output: Any = None,
    metadata: Optional[dict] = None,
    level: str | None = None,
    status_message: str | None = None,
) -> None:
    if not _is_ready():
        return
    try:
        _langfuse.update_current_span(
            output=output,
            metadata=metadata,
            level=level,
            status_message=status_message,
        )
    except Exception as e:  # noqa: BLE001
        logger.debug("Langfuse record_span_end 失败: {}", e)


# --------------------------------------------------------------------------- #
# NoOp 包装（未启用时的空实现）
# --------------------------------------------------------------------------- #

class _NoOpObservation:
    def update(self, **kw: Any) -> "_NoOpObservation":
        return self
    def end(self, **kw: Any) -> None:
        pass


class _ObservationWrapper:
    def __init__(self, inner: Any):
        self._inner = inner

    def update(self, **kw: Any) -> "_ObservationWrapper":
        try:
            self._inner.update(**kw)
        except Exception as e:  # noqa: BLE001
            logger.debug("Langfuse observation.update 失败: {}", e)
        return self


# --------------------------------------------------------------------------- #
# flush / shutdown
# --------------------------------------------------------------------------- #

def flush() -> None:
    if not _is_ready():
        return
    try:
        _langfuse.flush()
    except Exception as e:  # noqa: BLE001
        logger.debug("Langfuse flush 失败: {}", e)


def shutdown() -> None:
    if not _is_ready():
        return
    try:
        flush()
        _langfuse.shutdown()
    except Exception:  # noqa: BLE001
        pass
