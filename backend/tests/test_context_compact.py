"""Context compaction 回归测试 — 防止长对话压缩再次因导入错误而静默失效。"""
from __future__ import annotations

import pytest

from app.agent.services import context_compact


def _make_history(turns: int) -> list[dict]:
    history: list[dict] = []
    for i in range(turns):
        history.append({"role": "user", "content": f"用户问题 {i}：" + "x" * 50})
        history.append({"role": "assistant", "content": f"助手回答 {i}：" + "y" * 50})
    return history


@pytest.mark.asyncio
async def test_maybe_compact_history_reduces_length_when_long(monkeypatch):
    """长对话：旧段被压缩成一条 system 摘要，最近 4 轮完整保留，总长缩短。"""

    async def fake_chat(messages, **kwargs):
        return "对话摘要：用户咨询了充电桩安装容量与报价相关问题。"

    monkeypatch.setattr(
        "app.llm.langchain_llm.langchain_chat_with_fallback", fake_chat,
    )

    history = _make_history(10)  # 20 条消息 / 10 轮（≥ COMPACTION_MIN_TURNS=8）
    assert len(history) == 20

    result = await context_compact.maybe_compact_history(history)

    # 旧段压缩成 1 条 system 摘要
    assert result[0]["role"] == "system"
    assert "摘要" in result[0]["content"]
    # 总长缩短（20 → 1 摘要 + 最近 8 条 = 9）
    assert len(result) < len(history)
    # 最近 4 轮（8 条）原样保留
    assert result[-8:] == history[-8:]


@pytest.mark.asyncio
async def test_maybe_compact_history_skips_short_history():
    """短对话（< 8 轮）不触发压缩，原样返回。"""
    history = _make_history(3)  # 6 条消息 / 3 轮
    result = await context_compact.maybe_compact_history(history)
    assert result == history


@pytest.mark.asyncio
async def test_maybe_compact_history_failure_does_not_crash(monkeypatch):
    """LLM 调用失败时静默降级，返回原 history（不抛异常、不丢消息）。"""

    async def fake_chat(messages, **kwargs):
        raise RuntimeError("simulated llm failure")

    monkeypatch.setattr(
        "app.llm.langchain_llm.langchain_chat_with_fallback", fake_chat,
    )

    history = _make_history(10)
    result = await context_compact.maybe_compact_history(history)
    assert result == history
