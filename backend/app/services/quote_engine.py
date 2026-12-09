"""报价确定性计算引擎（方案 6.5：金额运算必须由代码完成，LLM 仅生成文案）。

输入：config = {
  "skus": [{"sku": "ANDC1-C640", "price": 6450000, "qty": 2, "name": "640kW 直流桩"}, ...],  # price 单位：分，必填
  "install_items": [{"name": "基础安装", "price": 30000}, ...],                             # 静态安装项，选填
  "custom_installs": [{"name": "液冷模块", "price": 600000, "qty": 1}, ...],                # 用户自定义配件/增值项，选填
}
输出：(amount_detail: dict, total_cents: int)   total 单位：分

业务规则：
- 价格全部来自产品目录（biz_product.price）或安装服务字典，禁止 LLM 输出 price
- 不支持 discount（业务层已移除折扣概念）
- custom_installs.price 是单价，内部乘以 qty
- 所有整数运算，无浮点误差
"""
from __future__ import annotations

from typing import Any

def calc_quote(config: dict[str, Any]) -> tuple[dict[str, Any], int]:
    skus = config.get("skus") or []
    install_items = config.get("install_items") or []
    custom_installs = config.get("custom_installs") or []

 # ---- 产品 SKU ----
    product_total = 0
    sku_lines = []
    for s in skus:
        price = int(s.get("price") or 0)
        qty = int(s.get("qty") or 1)
        if price <= 0 or qty <= 0:
            continue
        subtotal = price * qty
        product_total += subtotal
        sku_lines.append({
            "sku": s.get("sku", ""),
            "name": s.get("name", ""),
            "price": price,
            "qty": qty,
            "subtotal": subtotal,
        })

 # ---- 静态安装项（固定价，不分数量）----
    install_total = 0
    install_lines = []
    for it in install_items:
        price = int(it.get("price") or 0)
        if price <= 0:
            continue
        install_total += price
        install_lines.append({"name": it.get("name", ""), "price": price})

 # ---- 用户自定义配件/增值项（单价 × 数量）----
    custom_total = 0
    custom_lines = []
    for it in custom_installs:
        price = int(it.get("price") or 0)
        qty = int(it.get("qty") or 1)
        if price <= 0 or qty <= 0:
            continue
        subtotal = price * qty
        custom_total += subtotal
        custom_lines.append({
            "name": it.get("name", ""),
            "price": price,
            "qty": qty,
            "subtotal": subtotal,
        })

 # ---- 合计 ----
    accessory_total = install_total + custom_total
    subtotal = product_total + accessory_total

    detail = {
        "product_total": product_total,        # 产品合计（分）
        "accessory_total": accessory_total,    # 配件/增值项合计（分）
        "install_total": install_total,        # 静态安装小计（分）
        "custom_total": custom_total,          # 自定义配件小计（分）
        "subtotal": subtotal,                  # 总合计（分）
        "skus": sku_lines,                     # 产品明细
        "install_items": install_lines,        # 静态安装项明细
        "custom_installs": custom_lines,       # 自定义配件明细
    }
    return detail, subtotal
