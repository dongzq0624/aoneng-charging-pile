"""产品目录 API — biz_product（主表）+ biz_product_spec（规格表）。"""
from __future__ import annotations

import io
from typing import Any
from fastapi import APIRouter, Depends, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.response import error, success
from app.models.db.product import Product, ProductSpec
from app.models.db.install_item import InstallItem
from app.models.db.user import User

router = APIRouter(prefix="/product", tags=["产品目录"])

def _specs_to_json(specs: list[ProductSpec]) -> list[dict[str, str]]:
    """ORM ProductSpec 列表 → 前端用的 [{label, value}, ...]。"""
    return [{"label": s.label, "value": s.value} for s in sorted(specs, key=lambda x: (x.group_name, x.sort_index))]

def _extract_power_kw(specs: list[ProductSpec]) -> float:
    """从规格里找"额定功率"行，正则提取额定功率数值（kW 前那个数，不是 × 前的枪数）。

    规则：优先匹配 `[×x*]? 数字 kW` 中 kW 前的数字；
          "2×22 kW" → 22；"120 kW" → 120；"3.5kW" → 3.5。
    """
    import re
    for s in specs:
        if "额定功率" in s.label and s.value:
 # 匹配 "×/x/*? 数字 kW" — kW 前面那个数
            m = re.search(r"[×x*]?\s*(\d+(?:\.\d+)?)\s*(?:kW|千瓦|kWh)", s.value, re.IGNORECASE)
            if m:
                return float(m.group(1))
 # 兜底：直接取最后一个数字（避免 "2×22" 只取到 2）
            all_nums = re.findall(r"\d+(?:\.\d+)?", s.value)
            if all_nums:
                return float(all_nums[-1])
    return 0.0

def _first_match(specs: list[ProductSpec], *keywords: str) -> str:
    """按关键词匹配返回第一个匹配的规格值（用于列表页的"核心参数"pill）。"""
    for s in specs:
        for kw in keywords:
            if kw in s.label and s.value:
                return s.value
    return ""

def _extract_standard(specs: list[ProductSpec], name: str = "") -> str:
    """提取充电标准（国标 / 欧标 / 美标），按产品名称推断。

    规则：
      1. 若显式维护了"充电标准"规格项，直接采用（优先级最高）。
      2. 否则按产品名称判断：名称含"美标"→美标；含"欧标"→欧标。
      3. 名称未明确标注标准的，默认国标。
    """
    explicit = _first_match(specs, "充电标准")
    if explicit:
        return explicit
    if name:
        if "美标" in name:
            return "美标"
        if "欧标" in name:
            return "欧标"
    return "国标"

def _count_guns(specs: list[ProductSpec]) -> int:
    """从规格推断枪口数：扫描所有"枪口数量/充电接口"规格值，双枪/2×/两把=2，三枪/3×=3，否则默认 1。"""
    vals = [s.value for s in specs if s.value and ("枪口数量" in s.label or "充电接口" in s.label)]
    if any("三枪" in v or "3×" in v for v in vals):
        return 3
    if any("双枪" in v or "2×" in v or "两把" in v for v in vals):
        return 2
    return 1

def _product_list_view(p: Product) -> dict[str, Any]:
    """列表接口：主表字段 + 从 specs 提取的几个"核心参数"pill 字段。"""
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "category": p.category,
        "image": p.image or "",
        "standard": _extract_standard(p.specs, p.name),
        "powerKw": _extract_power_kw(p.specs),
        "voltage": _first_match(p.specs, "额定电压", "电压"),
        "gunCount": _count_guns(p.specs),
        "coolant": _first_match(p.specs, "冷却方式"),
        "protection": _first_match(p.specs, "防护等级"),
        "warrantyMonth": p.warranty_month,
        "price": float(p.price or 0),
        "status": p.status,
    }

def _product_view(p: Product) -> dict[str, Any]:
    """详情接口：主表字段 + specJson（完整规格）。"""
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "category": p.category,
        "subType": "",
        "image": p.image or "",
        "powerKw": _extract_power_kw(p.specs),
        "voltage": _first_match(p.specs, "额定电压", "电压"),
        "currentA": 0.0,
        "coolant": _first_match(p.specs, "冷却方式"),
        "gunCount": 0,
        "standard": _extract_standard(p.specs, p.name),
        "dimCm": "",
        "weightKg": 0.0,
        "protection": _first_match(p.specs, "防护等级"),
        "installComplexity": 3,
        "warrantyMonth": p.warranty_month,
        "price": float(p.price or 0),
        "status": p.status,
        "description": p.description or "",
        "kbDocId": None,
        "specJson": _specs_to_json(p.specs),
    }

def _install_view(i: InstallItem) -> dict[str, Any]:
    return {
        "id": i.id,
        "code": i.code,
        "name": i.name,
        "category": i.category,
        "unit": i.unit,
        "price": float(i.price or 0),
        "applicableProducts": i.applicable_products or ["*"],
        "description": i.description or "",
    }

@router.get("/list")
async def list_products(
    category: str | None = Query(None),
    power_min: float | None = None,
    power_max: float | None = None,
    coolant: str | None = None,
    standard: str | None = Query(None, description="按充电标准筛选：国标/欧标/美标"),
    status: int = Query(1, description="产品状态：1在售 / 2预售 / 0停产 / -1全部（默认1在售）"),
    keyword: str | None = Query(None, description="按 SKU 或 名称 模糊搜索"),
    pageNum: int = Query(1, ge=1, description="页码，从 1 开始"),
    pageSize: int = Query(10, ge=0, description="每页条数，0 表示不分页返回全量"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
 # 1) SQL 过滤：category / status / keyword
    stmt = select(Product).options(selectinload(Product.specs))
    if category:
        stmt = stmt.where(Product.category == category)
    if status >= 0:
        stmt = stmt.where(Product.status == status)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where((Product.sku.ilike(like)) | (Product.name.ilike(like)))
    rows = (await db.scalars(stmt)).all()

 # 2) 内存过滤 power_min/max / coolant / 构造视图（specs 里的条件无法直接 SQL 化）
    filtered: list[dict[str, Any]] = []
    for p in rows:
        v = _product_list_view(p)
        pw = v["powerKw"]
        if power_min is not None and pw < power_min:
            continue
        if power_max is not None and pw > power_max:
            continue
        if coolant and coolant not in (v["coolant"] or ""):
            continue
        if standard and v["standard"] != standard:
            continue
        filtered.append(v)

 # 3) 按额定功率升序
    filtered.sort(key=lambda x: x["powerKw"])

 # 4) 分页
    total = len(filtered)
    if pageSize <= 0:
        items = filtered
    else:
        start = (pageNum - 1) * pageSize
        end = start + pageSize
        items = filtered[start:end]

    return success(data={
        "items": items,
        "total": total,
        "pageNum": pageNum,
        "pageSize": pageSize if pageSize > 0 else total,
    })

@router.get("/{sku}")
async def get_product(
    sku: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Product).options(selectinload(Product.specs)).where(Product.sku == sku)
    p = (await db.scalars(stmt)).first()
    if not p:
        return success(data=None, message=f"SKU {sku} 不存在")
    return success(data=_product_view(p))

@router.get("/install/list")
async def list_install_items(
    category: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(InstallItem).where(InstallItem.status == 1)
    if category:
        stmt = stmt.where(InstallItem.category == category)
    stmt = stmt.order_by(InstallItem.category, InstallItem.price)
    rows = (await db.scalars(stmt)).all()
    return success(data=[_install_view(i) for i in rows])

class SpecUpsert(BaseModel):
    group_name: str = "电气系统"
    label: str
    value: str = ""
    sort_index: int = 0

class ProductUpsert(BaseModel):
    sku: str
    name: str
    category: str
    price: float = 0
    warranty_month: int = 36
    status: int = 1
    image: str = ""
    description: str = ""
    specs: list[SpecUpsert] = []

async def _assign_specs(db: AsyncSession, product: Product, specs_in: list[SpecUpsert]) -> list[ProductSpec]:
    """同步 specs：先 DELETE 旧行（flush 确保 DB 层生效），再注册新行到 session。

    必须 await！delete + flush 确保先删后插，避免 UNIQUE 约束冲突。
    """
    from sqlalchemy import delete
    assert product.id is not None, "_assign_specs 要求 product.id 已存在"

 # 1) DELETE 旧 specs + flush（Core 级 delete，直接命中 DB；flush 确保 SQLAlchemy 不会重排 INSERT/DELETE 顺序）
    await db.execute(delete(ProductSpec).where(ProductSpec.product_id == product.id))
    await db.flush()  # ← 关键：先 flush 让 DELETE 执行完，再 INSERT 新 specs

 # 2) 注册新 specs 到 session
    new_specs = [
        ProductSpec(
            product_id=product.id,
            group_name=s.group_name or "其他",
            label=s.label,
            value=s.value or "",
            sort_index=s.sort_index or i,
        )
        for i, s in enumerate(specs_in)
    ]
    db.add_all(new_specs)
    return new_specs

@router.post("")
async def create_product(
    body: ProductUpsert,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
 # Step 1: 先创建并 flush product，拿到 id（create 场景必须在 _assign_specs 之前）
    p = Product(
        sku=body.sku,
        name=body.name,
        category=body.category,
        price=body.price,
        warranty_month=body.warranty_month,
        status=body.status,
        image=body.image or "",
        description=body.description,
    )
    db.add(p)
    await db.flush()  # ← 关键：flush 后 p.id 有值

 # Step 2: 同步 specs（此时 p.id 已存在！注意 _assign_specs 是 async，必须 await）
    await _assign_specs(db, p, body.specs)

 # Step 3: commit + 强制刷新 specs relationship（expire_on_commit=False 必须手动刷新）
    await db.commit()
    await db.refresh(p)
    await db.refresh(p, attribute_names=["specs"])
    return success(data=_product_view(p))

@router.put("/{sku}")
async def update_product(
    sku: str,
    body: ProductUpsert,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Product).options(selectinload(Product.specs)).where(Product.sku == sku)
    p = (await db.scalars(stmt)).first()
    if not p:
        return error(code=404, message=f"SKU {sku} 不存在")
    p.name = body.name
    p.category = body.category
    p.price = body.price
    p.warranty_month = body.warranty_month
    p.status = body.status
    p.image = body.image or ""
    p.description = body.description

 # Step 1: 同步 specs（注意 _assign_specs 是 async，必须 await）
    await _assign_specs(db, p, body.specs)

 # Step 2: commit + 强制刷新 specs relationship
    await db.commit()
    await db.refresh(p)
    await db.refresh(p, attribute_names=["specs"])
    return success(data=_product_view(p))

@router.delete("/{sku}")
async def delete_product(
    sku: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p = (await db.scalars(select(Product).where(Product.sku == sku))).first()
    if not p:
        return error(code=404, message=f"SKU {sku} 不存在")
    await db.delete(p)
    await db.commit()
    return success(data=None, message="已删除")

# ==================== Excel 导入导出 ====================

EXCEL_HEADERS = [
    "SKU*", "产品名称*", "类型*", "单价(元)", "质保(月)", "状态(1在售/2预售/0停产)", "描述",
]

@router.get("/export/all")
async def export_products(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Product).options(selectinload(Product.specs))
    rows = (await db.scalars(stmt)).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "产品目录"
    ws.append(EXCEL_HEADERS)
    for p in rows:
        ws.append([
            p.sku, p.name, p.category,
            float(p.price or 0), p.warranty_month, p.status,
            p.description or "",
        ])
    widths = [16, 32, 10, 14, 10, 22, 40]
    from openpyxl.utils import get_column_letter
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=产品目录.xlsx"},
    )

@router.post("/import")
async def import_products(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    wb = load_workbook(io.BytesIO(data))
    ws = wb.active
    headers = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    col_idx = {h: i for i, h in enumerate(headers)}
    sku_idx = col_idx.get("SKU*")
    name_idx = col_idx.get("产品名称*")
    category_idx = col_idx.get("类型*")
    if sku_idx is None or name_idx is None:
        return error(code=400, message="Excel 缺少 SKU* 或 产品名称* 列")

    created = 0
    skipped = 0
    errors = 0
    error_list: list[str] = []

    for line_no, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        sku = row[sku_idx] if sku_idx is not None else None
        name = row[name_idx] if name_idx is not None else None
        category = row[category_idx] if category_idx is not None else None
        if not sku or not name:
            skipped += 1
            continue
        existing = (await db.scalars(select(Product).where(Product.sku == sku))).first()
        if existing:
            skipped += 1
            continue
        try:
            p = Product(sku=sku, name=name, category=category or "交流桩")
 # 简单字段从 Excel 读
            if "单价(元)" in col_idx and row[col_idx["单价(元)"]] is not None:
                p.price = float(row[col_idx["单价(元)"]])
            if "质保(月)" in col_idx and row[col_idx["质保(月)"]] is not None:
                p.warranty_month = int(float(row[col_idx["质保(月)"]]))
            db.add(p)
            created += 1
            if created % 50 == 0:
                await db.commit()
        except Exception as e:
            errors += 1
            error_list.append(f"第 {line_no} 行 {sku}: {e}")
    await db.commit()
    return success(data={"created": created, "skipped": skipped, "errors": errors, "errorDetail": error_list[:20]})

