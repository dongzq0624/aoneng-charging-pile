"""LangChain ChatModel 工厂 — 统一 LLM 实例，让 LangSmith 自动 trace 所有 LLM 调用。

设计原则：
1. 零侵入现有 client.py — 保留原 chat()/stream_chat() 作 fallback
2. 所有 LangGraph 节点应从此模块获取 llm 实例
3. DeepSeek 是主源，阿里云百炼 compatible-mode 作备源
4. ChatOpenAI 已内置 LangSmith 回调（读 LANGSMITH_* 环境变量）

用法：
    from app.llm.langchain_llm import get_chat_model, get_chat_stream_model
    llm = get_chat_model()
    resp = await llm.ainvoke([HumanMessage("你好")])

 # 流式
    llm_stream = get_chat_stream_model()
    async for chunk in llm_stream.astream([HumanMessage("你好")]):
        print(chunk.content, end="")
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from langchain_openai import ChatOpenAI

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# ============================================================================
# CircuitBreaker — LLM 主源熔断
# 连续 CIRCUIT_FAIL_THRESHOLD 次失败 → 暂停主源 CIRCUIT_COOLDOWN_SECONDS 秒
# 冷却期内直接走 fallback，避免每次都等 primary timeout 再 fallback
# ============================================================================

_CIRCUIT_FAIL_THRESHOLD = 5
_CIRCUIT_COOLDOWN_SECONDS = 60.0

_primary_fail_count: int = 0
_primary_circuit_open_until: float = 0.0


def _is_circuit_open() -> bool:
    """主源熔断是否开启。冷却期内跳过主源直接走备源。"""
    return time.monotonic() < _primary_circuit_open_until


def _record_primary_success() -> None:
    """主源调用成功 → 清零失败计数，关闭熔断。"""
    global _primary_fail_count, _primary_circuit_open_until
    if _primary_fail_count > 0:
        logger.info("[LLM Circuit] 主源恢复成功，关闭熔断")
    _primary_fail_count = 0
    _primary_circuit_open_until = 0.0


def _record_primary_failure() -> None:
    """主源调用失败 → 累加计数，达到阈值则开启熔断。"""
    global _primary_fail_count, _primary_circuit_open_until
    _primary_fail_count += 1
    if _primary_fail_count >= _CIRCUIT_FAIL_THRESHOLD:
        _primary_circuit_open_until = time.monotonic() + _CIRCUIT_COOLDOWN_SECONDS
        logger.warning(
            f"[LLM Circuit] 主源连续失败 {_primary_fail_count} 次，"
            f"熔断开启 {_CIRCUIT_COOLDOWN_SECONDS:.0f}s，冷却期内跳过主源"
        )

# ---- 单例缓存 ----
_primary_llm: ChatOpenAI | None = None
_primary_llm_stream: ChatOpenAI | None = None
_fallback_llm: ChatOpenAI | None = None

def get_chat_model(
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> ChatOpenAI:
    """主源（DeepSeek）非流式 ChatOpenAI 单例。"""
    global _primary_llm
    if _primary_llm is not None:
 # 如果调用方指定了不同的 temperature/max_tokens，返回配置化实例
        if temperature is None and max_tokens is None:
            return _primary_llm

    kwargs: dict[str, Any] = dict(
        base_url=settings.DEEPSEEK_BASE_URL,
        api_key=settings.DEEPSEEK_API_KEY,
        model=settings.DEEPSEEK_CHAT_MODEL,
        temperature=temperature if temperature is not None else settings.LLM_TEMPERATURE,
        max_tokens=max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS,
        streaming=False,
        max_retries=2,
    )
    if temperature is None and max_tokens is None and _primary_llm is None:
        _primary_llm = ChatOpenAI(**kwargs)
        return _primary_llm
    return ChatOpenAI(**kwargs)

def get_chat_stream_model(
    temperature: float | None = None,
) -> ChatOpenAI:
    """主源（DeepSeek）流式 ChatOpenAI 单例。"""
    global _primary_llm_stream
    if _primary_llm_stream is not None:
        if temperature is None:
            return _primary_llm_stream

    kwargs: dict[str, Any] = dict(
        base_url=settings.DEEPSEEK_BASE_URL,
        api_key=settings.DEEPSEEK_API_KEY,
        model=settings.DEEPSEEK_CHAT_MODEL,
        temperature=temperature if temperature is not None else settings.LLM_TEMPERATURE,
        streaming=True,
        max_retries=2,
    )
    if temperature is None and _primary_llm_stream is None:
        _primary_llm_stream = ChatOpenAI(**kwargs)
        return _primary_llm_stream
    return ChatOpenAI(**kwargs)

def get_fallback_chat_model() -> ChatOpenAI | None:
    """备源（阿里云百炼）非流式 ChatOpenAI — 主源失败时手动切。"""
    global _fallback_llm
    if _fallback_llm is not None:
        return _fallback_llm
    if not settings.LLM_FALLBACK_ENABLED or not settings.DASHSCOPE_API_KEY:
        return None
    _fallback_llm = ChatOpenAI(
        base_url=settings.DASHSCOPE_BASE_URL,
        api_key=settings.DASHSCOPE_API_KEY,
        model=settings.LLM_FALLBACK_MODEL,
        temperature=settings.LLM_TEMPERATURE,
        streaming=False,
        max_retries=1,
    )
    return _fallback_llm

async def langchain_chat_with_fallback(
    messages: list[dict],
    temperature: float | None = None,
    max_tokens: int | None = None,
    timeout: float = 30.0,
) -> str:
    """ChatOpenAI + 主备降级（替代旧 HTTP client 调用）。

    和原 client.chat() 等价，但走 LangChain → LangSmith 自动 trace。
    """
    from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage

    def _to_langchain_msgs(msgs: list[dict]) -> list[BaseMessage]:
        result: list[BaseMessage] = []
        for m in msgs:
            role = m.get("role", "user")
            content = str(m.get("content", ""))
            if role == "system":
                result.append(SystemMessage(content=content))
            elif role == "assistant":
                result.append(AIMessage(content=content))
            else:
                result.append(HumanMessage(content=content))
        return result

    lc_msgs = _to_langchain_msgs(messages)

 # 尝试主源（先查熔断）
    if not _is_circuit_open():
        try:
            llm = get_chat_model(temperature=temperature, max_tokens=max_tokens)
            resp = await asyncio.wait_for(llm.ainvoke(lc_msgs), timeout=timeout)
            _record_primary_success()
            return str(resp.content)
        except Exception as exc:  # noqa: BLE001
            _record_primary_failure()
            logger.warning(
                "LangChain LLM 主源失败 error_type={}，尝试备源", type(exc).__name__,
            )
    else:
        logger.info("[LLM Circuit] 主源熔断中，直接走备源")

 # 尝试备源
    fb = get_fallback_chat_model()
    if fb is None:
        raise RuntimeError("LLM 调用全部失败: DeepSeek + 备源均不可用")
    try:
        resp = await asyncio.wait_for(fb.ainvoke(lc_msgs), timeout=timeout)
        return str(resp.content)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"LLM 调用全部失败: {type(exc).__name__}") from exc

async def langchain_stream_chat_with_fallback(
    messages: list[dict],
    timeout: float = 30.0,
):
    """流式 ChatOpenAI + 主备降级（替代旧 HTTP client 调用）。"""
    from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage

    def _to_langchain_msgs(msgs: list[dict]) -> list[BaseMessage]:
        result: list[BaseMessage] = []
        for m in msgs:
            role = m.get("role", "user")
            content = str(m.get("content", ""))
            if role == "system":
                result.append(SystemMessage(content=content))
            elif role == "assistant":
                result.append(AIMessage(content=content))
            else:
                result.append(HumanMessage(content=content))
        return result

    lc_msgs = _to_langchain_msgs(messages)

 # 尝试主源（先查熔断）
    if not _is_circuit_open():
        try:
            llm = get_chat_stream_model()
            async def _stream(llm_instance: ChatOpenAI):
                async with asyncio.timeout(timeout):
                    async for chunk in llm_instance.astream(lc_msgs):
                        delta = getattr(chunk, "content", None)
                        if isinstance(delta, str) and delta:
                            yield delta

            async for delta in _stream(llm):
                yield delta
            _record_primary_success()
            return
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            _record_primary_failure()
            logger.warning(
                "LangChain LLM 流式主源失败 error_type={}，尝试备源", type(exc).__name__,
            )
    else:
        logger.info("[LLM Circuit] 主源熔断中，流式直接走备源")

 # 尝试备源（非流式）
    fb = get_fallback_chat_model()
    if fb is None:
        raise RuntimeError("LLM 流式全部失败: DeepSeek + 备源均不可用")
    try:
        resp = await asyncio.wait_for(fb.ainvoke(lc_msgs), timeout=timeout)
        content = str(resp.content)
 # 模拟流式：按 4 字符块 yield
        for i in range(0, len(content), 4):
            yield content[i : i + 4]
            await asyncio.sleep(0.02)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"LLM 流式全部失败: {type(exc).__name__}") from exc
