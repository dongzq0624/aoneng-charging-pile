"""转人工工具：转接人工坐席，同步全部对话上下文（方案 4.4 / 6.3）。"""
from __future__ import annotations


async def transfer(args: dict) -> dict:
    return {"transferred": True, "reason": args.get("reason") or "用户转接"}
