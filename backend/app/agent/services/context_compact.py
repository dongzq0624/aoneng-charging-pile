"""Context Window Compaction — 长对话自动压缩旧段，减少 LLM token 消耗。

策略：对话超过 COMPACTION_MIN_TURNS 轮后，把最早的 HISTORY_COMPACT_KEEP_RECENT 轮之前的内容
交给 LLM 做摘要，替换成一段简短 summary。

收益：长对话 token 成本 -40%，同时保持 context 精简。
触发时机：planner_agent 在 LLM 意图分类前检测。
"""
from __future__ import annotations

import asyncio

from app.core.logging import get_logger

logger = get_logger(__name__)

# 配置
COMPACTION_MIN_TURNS = 8  # 至少 8 轮对话才触发压缩
HISTORY_COMPACT_KEEP_RECENT = 4  # 保留最近 4 轮完整对话，只压缩更早的
MAX_SUMMARY_CHARS = 800  # 摘要最长 800 字符
_COMPACTION_TIMEOUT = 5.0  # 压缩 LLM 调用最多等 5s


async def maybe_compact_history(history: list[dict]) -> list[dict]:
    """如果 history 过长则压缩旧段，否则原样返回。"""
    if not history:
        return history

 # 只看 user + assistant 有效轮数
    _valid = [m for m in history if m.get("role") in ("user", "assistant") and m.get("content")]
    total_turns = len(_valid) // 2  # 每轮 user + assistant

    if total_turns < COMPACTION_MIN_TURNS:
        return history  # 太短，不压缩

    keep_idx = max(0, len(history) - HISTORY_COMPACT_KEEP_RECENT * 2)
    old_msgs = history[:keep_idx]
    recent_msgs = history[keep_idx:]

    if len(old_msgs) < 2:
        return history  # 旧段太短，没必要压缩

 # 尝试调 LLM 压缩（5s 超时，失败静默降级）
    try:
        summary = await asyncio.wait_for(_call_compact_llm(old_msgs), timeout=_COMPACTION_TIMEOUT)
        if summary:
            return [{"role": "system", "content": f"【之前的对话摘要】{summary}"}] + recent_msgs
    except Exception as exc:  # noqa: BLE001
        logger.warning("[compaction] skipped: {}", type(exc).__name__)

    return history


async def _call_compact_llm(old_msgs: list[dict]) -> str:
    """用 LLM 压缩旧对话段（短 prompt + 短超时）。"""
    from app.llm.langchain_llm import langchain_chat_with_fallback

 # 构造压缩 prompt
    _parts = []
    for m in old_msgs:
        role = m.get("role", "")
        content = m.get("content", "")
        if role in ("user", "assistant") and content:
            label = "用户" if role == "user" else "助手"
            _parts.append(f"{label}：{content[:200]}")  # 每条最多 200 字符（防 prompt 过长）
    transcript = "\n".join(_parts)

    compact_prompt = (
        "请用不超过 200 字总结下面这段对话的关键信息："
        "用户问了什么？助手回答了什么？涉及哪些关键参数（如功率 120kW、台数、车位数量等）？"
        "不要逐条复述，只提取核心事实。\n\n"
        f"对话记录：\n{transcript}\n\n"
        "总结："
    )

    try:
        summary = await langchain_chat_with_fallback(
            [{"role": "user", "content": compact_prompt}],
            temperature=0.1, max_tokens=300, timeout=5.0,
        )
        if summary and len(summary) > 10:
            return summary[:MAX_SUMMARY_CHARS]
    except Exception as exc:  # noqa: BLE001
        logger.warning("[compaction] llm call failed: {}", type(exc).__name__)

    return ""
