"""产品参数查询工具：查结构化 MySQL（方案 6.3 / 9.3，精确可控）。"""
from __future__ import annotations


async def query_product(args: dict) -> dict:
    sku = args.get("sku") or args.get("product_model")
    # TODO: 查 products 表；骨架返回 mock
    catalog = {
        "AEV-7K": {"name": "交流充电桩 7kW", "power": "7kW", "price": 299900},
        "AEV-11K": {"name": "交流充电桩 11kW", "power": "11kW", "price": 399900},
        "AEV-120K": {"name": "直流快充桩 120kW", "power": "120kW", "price": 599900},
    }
    info = catalog.get(sku, {"name": f"产品 {sku}", "power": "-", "price": 0})
    return {"sku": sku, **info}
