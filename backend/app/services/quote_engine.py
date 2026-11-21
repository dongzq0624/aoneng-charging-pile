"""报价确定性计算引擎（方案 6.5：金额运算必须由代码完成，LLM 仅生成文案）。

输入：config = {
  "skus": [{"sku": "AEV-7K", "price": 299900, "qty": 1}, ...],   # price 单位：分
  "install_items": [{"name": "基础安装", "price": 30000}, ...],
  "discount": 0.95,   # 优惠折扣 0~1
}
输出：(amount_detail: dict, total: int)   total 单位：分
"""
from __future__ import annotations

from typing import Any


def calc_quote(config: dict[str, Any]) -> tuple[dict[str, Any], int]:
    skus = config.get("skus") or []
    install_items = config.get("install_items") or []
    discount = float(config.get("discount") or 1.0)

    product_total = 0
    sku_lines = []
    for s in skus:
        price = int(s.get("price", 0))
        qty = int(s.get("qty", 0))
        subtotal = price * qty
        product_total += subtotal
        sku_lines.append({"sku": s.get("sku"), "qty": qty, "price": price, "subtotal": subtotal})

    install_total = 0
    install_lines = []
    for it in install_items:
        price = int(it.get("price", 0))
        install_total += price
        install_lines.append({"name": it.get("name"), "price": price})

    subtotal = product_total + install_total
    discount_amount = int(round(subtotal * (1 - discount)))
    total = subtotal - discount_amount

    detail = {
        "product_total": product_total,
        "install_total": install_total,
        "subtotal": subtotal,
        "discount": discount,
        "discount_amount": discount_amount,
        "skus": sku_lines,
        "install_items": install_lines,
    }
    return detail, total
