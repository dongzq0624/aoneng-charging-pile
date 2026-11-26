"""统一 LLM Client：主源 DeepSeek + 备源阿里云百炼（OpenAI 兼容）自动降级。

chat() / stream_chat() 在主源失败（超时 / 连接 / 服务端错误）时，
自动重试备源；备源也失败才向上抛异常。Langfuse trace 会记录实际使用的后端。
"""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator, Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

LLM_REQUEST_TIMEOUT_SECONDS = 30.0

# -------------------------------------------------------------- #
# 客户端单例（主源 + 备源）
# -------------------------------------------------------------- #

_primary_client = None
_fallback_client = None


def _make_client(api_key: str, base_url: str):
    try:
        from openai import AsyncOpenAI  # type: ignore

        return AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=LLM_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )
    except Exception as e:  # noqa: BLE001
        logger.debug("OpenAI SDK 初始化失败: {}", e)
        return None


def _get_primary():
    global _primary_client
    if _primary_client is not None:
        return _primary_client
    if not settings.DEEPSEEK_API_KEY:
        return None
    _primary_client = _make_client(settings.DEEPSEEK_API_KEY, settings.DEEPSEEK_BASE_URL)
    return _primary_client


def _get_fallback():
    """阿里云百炼 OpenAI 兼容端点（DASHSCOPE_BASE_URL 复用）。"""
    global _fallback_client
    if _fallback_client is not None:
        return _fallback_client
    if not settings.LLM_FALLBACK_ENABLED:
        return None
    if not settings.DASHSCOPE_API_KEY:
        return None
    _fallback_client = _make_client(settings.DASHSCOPE_API_KEY, settings.DASHSCOPE_BASE_URL)
    return _fallback_client


def _backend_plan(preferred_model: str | None = None) -> list[tuple[str, object | None, str]]:
    """返回 [(backend_name, client, model), ...] 调用计划。

    优先用主源指定的 preferred_model，备源用 LLM_FALLBACK_MODEL。
    """
    primary_model = preferred_model or settings.DEEPSEEK_CHAT_MODEL
    fallback_model = settings.LLM_FALLBACK_MODEL
    plan: list[tuple[str, object | None, str]] = []
    plan.append(("primary", _get_primary(), primary_model))
    fb_client = _get_fallback()
    if fb_client is not None:
        plan.append(("fallback", fb_client, fallback_model))
    # 过滤掉 client 为 None 的项
    return [(name, c, m) for name, c, m in plan if c is not None]


def _try_observe_generation():
    """返回 v5 observe_generation context manager，未启用时返回 None。"""
    try:
        from app.core.observability import observe_generation

        return observe_generation
    except Exception:  # noqa: BLE001
        return None


# -------------------------------------------------------------- #
# 同步 chat() — 主备降级
# -------------------------------------------------------------- #

async def chat(
    messages: list[dict],
    model: Optional[str] = None,
    stream: bool = False,
    session_id: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> str:
    """同步调用。主源失败自动切备源。所有后端都不可用时抛 RuntimeError。

    RAG 场景建议 temperature=0.3（低温度，更确定性、少幻觉），
    不传则走 settings.LLM_TEMPERATURE 默认值。
    """
    from app.core.config import settings

    plan = _backend_plan(model)
    if not plan:
        raise RuntimeError("LLM 未配置（主源+备源均不可用）")

    observe_gen = _try_observe_generation()
    last_error: Exception | None = None

    llm_temperature = temperature if temperature is not None else settings.LLM_TEMPERATURE
    llm_max_tokens = max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS

    for backend_name, client, use_model in plan:
        ctx = None
        obs = None
        try:
            ctx = (
                observe_gen(
                    f"llm_chat[{backend_name}]",
                    input_val=messages,
                    metadata={"backend": backend_name, "model": use_model,
                              "temperature": llm_temperature, "max_tokens": llm_max_tokens},
                    session_id=session_id,
                )
                if observe_gen is not None
                else None
            )
            if ctx is not None:
                obs = ctx.__enter__()

            started_at = time.perf_counter()
            create_kwargs = dict(
                model=use_model, messages=messages, stream=stream,
                temperature=llm_temperature, max_tokens=llm_max_tokens,
            )
            resp = await asyncio.wait_for(
                client.chat.completions.create(**create_kwargs),
                timeout=LLM_REQUEST_TIMEOUT_SECONDS,
            )
            elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
            logger.info(
                "LLM 调用成功 backend={} model={} elapsed_ms={}",
                backend_name, use_model, elapsed_ms,
            )
            if stream:
                if obs is not None:
                    obs.update(output="", metadata={"stream": True})
                    ctx.__exit__(None, None, None)
                return ""

            content = resp.choices[0].message.content or ""
            try:
                usage = getattr(resp, "usage", None)
                usage_details = {
                    "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                    "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
                    "total_tokens": getattr(usage, "total_tokens", 0) or 0,
                } if usage is not None else {}
            except Exception:
                usage_details = {}

            if obs is not None:
                obs.update(
                    output=content,
                    metadata={
                        "backend": backend_name,
                        "model": use_model,
                        "elapsed_ms": elapsed_ms,
                        "usage": usage_details,
                    },
                )
                ctx.__exit__(None, None, None)
            return content

        except Exception as e:  # noqa: BLE001
            last_error = e
            logger.warning(
                "LLM 调用失败 backend={} model={} error_type={}",
                backend_name, use_model, type(e).__name__,
            )
            # 清理当前后端的 generation trace，记录失败后继续尝试备源
            if ctx is not None and obs is not None:
                try:
                    obs.update(metadata={"error": str(e)[:200], "backend": backend_name})
                    ctx.__exit__(None, None, None)
                except Exception:
                    pass
            continue

    raise RuntimeError(f"LLM 调用全部失败: {type(last_error).__name__}") from last_error


# -------------------------------------------------------------- #
# 流式 stream_chat() — 主备降级
# -------------------------------------------------------------- #

async def stream_chat(
    messages: list[dict],
    model: Optional[str] = None,
    session_id: Optional[str] = None,
) -> AsyncIterator[str]:
    """流式调用。主源失败自动切备源，yield 原始 token 流。"""
    plan = _backend_plan(model)
    if not plan:
        raise RuntimeError("LLM 未配置（主源+备源均不可用）")

    observe_gen = _try_observe_generation()
    last_error: Exception | None = None

    for backend_name, client, use_model in plan:
        ctx = None
        obs = None
        stream = None
        gathered: list[str] = []
        try:
            ctx = (
                observe_gen(
                    f"llm_stream_chat[{backend_name}]",
                    input_val=messages,
                    metadata={"backend": backend_name, "model": use_model},
                    session_id=session_id,
                )
                if observe_gen is not None
                else None
            )
            if ctx is not None:
                obs = ctx.__enter__()

            started_at = time.perf_counter()
            async with asyncio.timeout(LLM_REQUEST_TIMEOUT_SECONDS):
                stream = await client.chat.completions.create(
                    model=use_model,
                    messages=messages,
                    stream=True,
                )
                async for event in stream:
                    if not event.choices:
                        continue
                    delta = event.choices[0].delta.content
                    if isinstance(delta, str) and delta:
                        gathered.append(delta)
                        yield delta
            elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
            logger.info(
                "LLM 流式成功 backend={} model={} elapsed_ms={} tokens={}",
                backend_name, use_model, elapsed_ms, len(gathered),
            )
            if obs is not None:
                obs.update(
                    output="".join(gathered),
                    metadata={
                        "backend": backend_name,
                        "model": use_model,
                        "elapsed_ms": elapsed_ms,
                        "token_count": len(gathered),
                    },
                )
                ctx.__exit__(None, None, None)
            return  # 成功后停止尝试后续后端
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning(
                "LLM 流式失败 backend={} model={} error_type={}",
                backend_name, use_model, type(exc).__name__,
            )
            if obs is not None and ctx is not None:
                try:
                    obs.update(metadata={"error": str(exc)[:200]})
                    ctx.__exit__(None, None, None)
                except Exception:
                    pass
            continue  # 继续尝试备源
        finally:
            if stream is not None:
                close = getattr(stream, "close", None)
                if close is not None:
                    try:
                        await close()
                    except Exception:  # noqa: BLE001
                        pass

    raise RuntimeError(f"LLM 流式全部失败: {type(last_error).__name__}") from last_error
