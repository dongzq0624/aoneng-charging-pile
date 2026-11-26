"""订单/施工进度查询工具：对接外部系统，带超时熔断（方案 6.3）。"""
from __future__ import annotations

from app.services.iot_client import query_order as fetch_order


async def query_order(args: dict) -> dict:
    order_no = args.get("order_no") or args.get("order_number") or "UNKNOWN"
    return await fetch_order(order_no)
