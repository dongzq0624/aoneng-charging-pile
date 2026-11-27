"""Agent 可调用工具：产品目录查询。"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.models.db.product import Product, ProductSpec


async def query_product_async(args: dict[str, Any]) -> dict[str, Any]:
    args = args or {}
    sku = args.get("sku") or args.get("product_model")

    stmt = select(Product).options(selectinload(Product.specs)).where(Product.status == 1)

    if sku:
        stmt = stmt.where(Product.sku == sku)
    else:
        v = args.get("category")
        if v:
            stmt = stmt.where(Product.category == v)

    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(stmt)).all()

    # 从 specs 提取字段 + 内存过滤
    def _kw(specs):
        for s in specs:
            if "额定功率" in s.label and s.value:
                m = re.search(r"[×x*]?\s*(\d+(?:\.\d+)?)\s*(?:kW|千瓦|kWh)", s.value, re.IGNORECASE)
                if m: return float(m.group(1))
                all_nums = re.findall(r"\d+(?:\.\d+)?", s.value)
                if all_nums: return float(all_nums[-1])
        return 0.0

    def _get(specs, *kws):
        for s in specs:
            for kw in kws:
                if kw in s.label and s.value:
                    return s.value
        return ""

    pw = args.get("power_kw") or args.get("power")
    if pw:
        try:
            pw = float(pw)
            rows = [r for r in rows if abs(_kw(r.specs) - pw) <= 5]
        except ValueError:
            pass

    results = []
    for p in rows[:10]:
        results.append({
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "power_kw": _kw(p.specs),
            "price": float(p.price or 0),
            "warranty_month": p.warranty_month,
            "voltage": _get(p.specs, "额定电压"),
            "coolant": _get(p.specs, "冷却方式"),
            "protection": _get(p.specs, "防护等级"),
            "specs": [{"group": s.group_name, "label": s.label, "value": s.value} for s in sorted(p.specs, key=lambda x: (x.group_name, x.sort_index))],
        })

    return {"found": bool(results), "count": len(results), "products": results}


def query_product(args: dict) -> dict[str, Any]:
    import asyncio
    return asyncio.run(query_product_async(args))


TOOL_DEFINITION = {
    "name": "query_charging_pile",
    "description": "查询充电桩产品目录（按 SKU、类型、功率等筛选）",
    "parameters": {
        "type": "object",
        "properties": {
            "sku": {"type": "string", "description": "规格型号，如 ANDC1-120HP2"},
            "category": {"type": "string", "enum": ["交流桩", "直流桩", "超充桩", "便携桩"]},
            "power_kw": {"type": "number", "description": "额定功率 kW，允许 ±5kW 匹配"},
        },
    },
}
