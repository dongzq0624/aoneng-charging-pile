"""报价生成工具：金额由确定性引擎计算，LLM 仅生成文案（方案 6.5）。写操作，需人审确认。"""
from __future__ import annotations

from app.services.quote_engine import calc_quote


async def generate(args: dict) -> dict:
    detail, total = calc_quote(args)
    return {"amount_detail": detail, "total_amount": total, "needs_confirm": True}
