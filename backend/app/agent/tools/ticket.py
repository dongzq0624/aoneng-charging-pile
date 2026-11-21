"""工单创建工具：写操作，需人审确认（方案 6.2）。"""
from __future__ import annotations

import time


async def create(args: dict) -> dict:
    ticket_no = f"T{int(time.time())}"
    # TODO: 经人审确认后写入 biz_ticket 表
    return {"ticket_no": ticket_no, "status": "pending_confirm", "needs_confirm": True}
