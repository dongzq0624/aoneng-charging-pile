"""报价中心接口：报价生成（确定性引擎）、查询、导出。

核心设计：**所有产品数据（name/price/image/category）均来自 biz_product 产品目录**，
前端只提交 SKU + 数量，后端按 SKU 回查产品目录补全权威字段。

路径与前端 src/api/quote.ts 对齐：
  GET  /quote/list           列表
  POST /quote/generate       生成
  GET  /quote/{quote_id}     详情
  GET  /quote/{quote_id}/export  导出 PDF（骨架）
"""
from __future__ import annotations

import re as _re
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import formatters as fmt
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.response import success
from app.models.db.quote import Quote
from app.models.db.quote_audit import QuoteAuditLog
from app.models.db.user import User
from app.models.schemas.quote import QuoteCreateRequest, QuoteUpdateRequest
from app.services.quote_engine import calc_quote
from app.services.quote_pdf import generate_quote_pdf

async def _resolve_quote(
    db: AsyncSession,
    quote_id: str,
    user_id: int | None = None,
) -> Quote:
    """统一解析 quote_id：
    - 纯数字 → 按主键 id 查（兼容看板 / 老前端）
    - 带 Q 前缀或非数字 → 按 quote_no 查（兼容 Agent 直接传 Q1795762989）
    """
    stripped = quote_id.strip()
    quote: Quote | None = None
    if stripped.isdigit():
        quote = await db.get(Quote, int(stripped))
    if quote is None:
        quote = (await db.scalar(
            select(Quote).where(Quote.quote_no == stripped).limit(1)
        ))
    if quote is None:
        raise NotFoundError("报价单不存在")
    if user_id is not None and quote.user_id != user_id:
        raise HTTPException(status_code=403, detail="无权访问")
    return quote

router = APIRouter(prefix="/quote", tags=["报价中心"])
logger = get_logger(__name__)

# ========== Agent 报价单保存（用户主动点击"保存到报价订单"触发） ==========

_AGENT_SAVE_REQUIRED = ["config", "amount_detail", "total_amount"]

def _validate_agent_save(payload: dict) -> list[str]:
    """前置校验 — 返回错误列表，空列表表示通过。

    校验项：
    - 必填字段：quote_no / config / total_amount（customer_name 改为可选）
    - config.skus 至少 1 条
    - 金额 > 0
    - SKU 价格合理（>0）
    """
    errs: list[str] = []
    for k in ("quote_no", "config", "total_amount"):
        if not payload.get(k) and payload.get(k) != 0:
            errs.append(f"缺少必填字段: {k}")

 # customer_name 改为可选：只校验长度（如果有值）
    customer_name = (payload.get("customer_name") or "").strip()
    if customer_name and len(customer_name) > 128:
        errs.append("客户名称过长（>128 字符）")

    config = payload.get("config") or {}
    skus = config.get("skus") or []
    if not isinstance(skus, list) or len(skus) == 0:
        errs.append("报价项目不能为空（至少包含 1 款充电桩）")
    else:
        for i, s in enumerate(skus):
            if not s.get("sku"):
                errs.append(f"第 {i + 1} 款产品缺少 SKU")
                continue
            if int(s.get("qty") or 0) <= 0:
                errs.append(f"第 {i + 1} 款产品 {s.get('sku')} 数量必须 > 0")
            price = int(s.get("price") or 0)
            if price <= 0:
                errs.append(f"第 {i + 1} 款产品 {s.get('sku')} 单价必须 > 0")

    total = int(payload.get("total_amount") or 0)
    if total <= 0:
        errs.append("报价金额必须 > 0")

    return errs

@router.post("/agent-save")
async def agent_save_quote(
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Agent 报价单保存接口 — 用户点击「保存到报价订单」触发。

    请求体 = artifact 本身（从 ChatMessage.artifacts 里拿出来提交）：
    {
        "no": "Q1795762989",
        "config": {skus: [...], install_items: [...], custom_installs: [...]},
        "amount_detail": {...},
        "total_amount": 12397000,
        "customer": "国网浙江",      # 可选（会回填到 customer_name）
        "customer_name": "国网浙江",  # 可选（与 customer 二选一）
        "remark": "",
        "session_id": 999,            # 可选，审计用
    }

    原子性：校验通过后单事务写入 biz_quote + quote_audit_log。
    """
    import time as _t
    start = _t.time()

    payload = dict(body)
 # 兼容：artifact 顶层用 "no" 不用 "quote_no"，用 "customer" 不用 "customer_name"，用 "amount" 不用 "total_amount"
    if not payload.get("quote_no"):
        payload["quote_no"] = payload.get("no", "")
    if not payload.get("customer_name"):
        payload["customer_name"] = payload.get("customer", "")
    if not payload.get("total_amount"):
        payload["total_amount"] = payload.get("amount", 0)

    audit_session_id = payload.pop("session_id", None)
    payload_snapshot = {
        "quote_no": payload.get("quote_no"),
        "customer_name": payload.get("customer_name"),
        "total_amount": payload.get("total_amount"),
        "sku_count": len((payload.get("config") or {}).get("skus") or []),
    }

 # ---- 1. 校验 ----
    errs = _validate_agent_save(payload)
    if errs:
        duration_ms = int((_t.time() - start) * 1000)
        log = QuoteAuditLog(
            user_id=user.id, session_id=audit_session_id,
            quote_no=payload_snapshot["quote_no"] or "",
            action="agent_save", status="validated_invalid",
            duration_ms=duration_ms,
            payload_snapshot=payload_snapshot,
            error_msg="; ".join(errs)[:500],
        )
        db.add(log); await db.commit()
        return HTTPException(status_code=400, detail={"message": "报价单校验失败", "errors": errs})

 # ---- 2. 原子写 biz_quote + quote_audit_log ----
    try:
        quote_no = payload["quote_no"]
 # 幂等：如果已存在（用户重试 / 并发点击），直接返回
        existing = await db.scalar(select(Quote).where(Quote.quote_no == quote_no))
        if existing:
            duration_ms = int((_t.time() - start) * 1000)
            log = QuoteAuditLog(
                user_id=user.id, session_id=audit_session_id,
                quote_no=quote_no, action="agent_save", status="success_idempotent",
                duration_ms=duration_ms, payload_snapshot=payload_snapshot,
            )
            db.add(log); await db.commit()
            return success(data={"quote_no": quote_no, "id": existing.id, "idempotent": True}, message="报价单已存在")

 # 新建
        quote = Quote(
            quote_no=quote_no,
            user_id=user.id,
            customer_name=payload["customer_name"],
            config=payload["config"],
            amount_detail=payload.get("amount_detail") or {},
            total_amount=int(payload["total_amount"]),
            status="pending_confirm",
            remark=payload.get("remark") or "",
            pdf_url=payload.get("pdf_url") or "",
        )
        db.add(quote)

        duration_ms = int((_t.time() - start) * 1000)
        log = QuoteAuditLog(
            user_id=user.id, session_id=audit_session_id,
            quote_no=quote_no, action="agent_save", status="success",
            duration_ms=duration_ms, payload_snapshot=payload_snapshot,
        )
        db.add(log)

        await db.commit()
        logger.info("Agent 报价单保存成功 quote_no=%s user=%d duration_ms=%d", quote_no, user.id, duration_ms)

        return success(
            data={"quote_no": quote_no, "id": quote.id},
            message="报价单已保存到报价订单",
        )

    except Exception as exc:  # noqa: BLE001 — 回滚 + 审计
        await db.rollback()
        duration_ms = int((_t.time() - start) * 1000)
        try:
            log = QuoteAuditLog(
                user_id=user.id, session_id=audit_session_id,
                quote_no=payload_snapshot["quote_no"] or "",
                action="agent_save", status="failed",
                duration_ms=duration_ms, payload_snapshot=payload_snapshot,
                error_msg=f"{type(exc).__name__}: {exc}"[:500],
            )
            db.add(log); await db.commit()
        except Exception:  # noqa: BLE001
            logger.warning("审计日志写入失败: %s", exc)
        logger.error("Agent 报价单保存失败 err=%s", exc, exc_info=True)
        return HTTPException(status_code=500, detail={"message": "保存失败，请重试", "error": str(exc)})

# ============================================================================
# 产品目录权威数据源辅助
# ============================================================================

async def _fetch_products_by_skus(db: AsyncSession, sku_list: list[str]) -> dict[str, dict]:
    """批量从 biz_product 查产品目录，返回 {sku: {sku, name, category, price_cents, image}}.

    price_cents 是 int（分），由数据库 Decimal price（元）×100 得到。
    """
    if not sku_list:
        return {}
    from app.models.db.product import Product  # 延迟导入避免循环
    stmt = select(Product).where(Product.sku.in_(sku_list), Product.status == 1)
    rows = (await db.scalars(stmt)).all()
    result: dict[str, dict] = {}
    for p in rows:
        price_cents = int(round(float(p.price or 0) * 100))
        result[p.sku] = {
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "price_cents": price_cents,
            "image": p.image or "",
        }
    return result

def _build_sku_line(sku: str, qty: int, catalog: dict[str, dict]) -> dict:
    """把 SKU + 数量 + 产品目录数据 → 标准 sku 明细行（单位：分）。"""
    p = catalog.get(sku)
    if p:
        price = p["price_cents"]
        return {
            "sku": sku,
            "name": p["name"],
            "category": p["category"],
            "image": p["image"],
            "price": price,
            "qty": qty,
            "unit": "台",
            "remark": "",
            "subtotal": price * qty,
        }
 # 目录没找到（可能是 legacy 数据），用 SKU 本身做 name 兜底
    return {
        "sku": sku,
        "name": sku,
        "category": "",
        "image": "",
        "price": 0,
        "qty": qty,
        "unit": "项",
        "remark": "",
        "subtotal": 0,
    }

# ============================================================================
# config / amount_detail 标准化
# ============================================================================

async def _normalize_quote_detail(
    q: Quote,
    db: AsyncSession,
) -> dict:
    """标准化 quote → 返回 {skus, accessories, services, amount_detail}。

    三种 config 形态（全部兼容）：
    A) 历史数据修正后（data-fix 脚本）: {skus:[...], accessories:[...], services:[...]}
    B) 看板新生成（quote_engine）:      {skus:[...], install_items:[...]}   ← install_items 归入 accessories
    C) 最旧格式（只剩 #5 以前的旧 LLM）: {items:["DC-120kW 直流桩 × 4", ...]} ← 兜底分类
    """
    cfg = q.config if isinstance(q.config, dict) else {}
    adet = q.amount_detail if isinstance(q.amount_detail, dict) else {}

 # ============ 提取 skus 并查产品目录 ============
    raw_sku_lines: list[tuple[str, int]] = []
    if "skus" in cfg and isinstance(cfg.get("skus"), list):
        for s in cfg["skus"]:
            if isinstance(s, dict) and s.get("sku"):
                raw_sku_lines.append((str(s["sku"]), int(s.get("qty", 1))))

    catalog = await _fetch_products_by_skus(db, [sku for sku, _ in raw_sku_lines])
    skus = [_build_sku_line(sku, qty, catalog) for sku, qty in raw_sku_lines]

 # ============ 提取 accessories ============
    accessories: list[dict] = []
 # 历史修正数据
    if isinstance(cfg.get("accessories"), list):
        accessories.extend(cfg["accessories"])
 # 看板 install_items（安装服务属于配件/增值服务）
    if isinstance(cfg.get("install_items"), list):
        for it in cfg["install_items"]:
            if isinstance(it, dict):
                accessories.append({
                    "name": it.get("name", "安装服务"),
                    "price": int(it.get("price", 0)),
                })
 # 看板 custom_installs（用户手动添加的自定义配件/增值项）
    if isinstance(cfg.get("custom_installs"), list):
        for it in cfg["custom_installs"]:
            if isinstance(it, dict):
                qty = int(it.get("qty", 1))
                unit_price = int(it.get("price", 0))
                accessories.append({
                    "name": it.get("name", "自定义项"),
                    "price": unit_price * qty,
                })

 # ============ 提取 services ============
    services: list[dict] = []
    if isinstance(cfg.get("services"), list):
        services.extend(cfg["services"])

 # ============ 最旧格式兜底（只剩极少量没修正的） ============
    if not raw_sku_lines and "items" in cfg:
        for raw in cfg.get("items", []):
            if not isinstance(raw, str):
                continue
            m = _re.search(r"[×xX]\s*(\d+)", raw)
            qty = int(m.group(1)) if m else 1
 # 尝试匹配产品目录关键词 → skus
            matched = False
            for kw in ["DC-", "AC-", "超充", "群充", "储充", "充储", "功率", "直流桩", "交流桩"]:
                if kw in raw:
 # 目录没精确匹配，归入 accessories 避免丢失
                    accessories.append({"name": raw, "price": 0})
                    matched = True
                    break
            if not matched:
                services.append({"name": raw, "price": 0})

 # ============ 合并 amount_detail ============
    product_total  = sum(s["subtotal"] for s in skus)
    access_total   = sum(a.get("price", 0) for a in accessories)
    service_total  = sum(sv.get("price", 0) for sv in services)
    amount_detail = dict(adet)
    amount_detail.update({
        "skus": skus,
        "accessories": accessories,
        "services": services,
        "product_total": product_total,
        "accessory_total": access_total,
        "service_total": service_total,
        "subtotal": product_total + access_total + service_total,
    })

    return {"skus": skus, "accessories": accessories, "services": services, "amount_detail": amount_detail}

async def _quote_view(q: Quote, db: AsyncSession) -> dict:
    norm = await _normalize_quote_detail(q, db)
    cfg = q.config or {}
    adet = norm["amount_detail"]
    return {
        "id": q.id,
        "no": q.quote_no,
        "status": fmt.quote_status_label(q.status),
        "status_code": q.status,
        "customer": q.customer_name,
        "config": norm["skus"],           # 列表页只用 skus 简略显示
        "config_raw": cfg,
 # 详情页三层（后端已按产品目录补全 + 分类）
        "skus": norm["skus"],
        "accessories": norm["accessories"],
        "services": norm["services"],
        "amount": round(q.total_amount / 100, 2),
        "amount_detail": adet,
        "remark": q.remark,
        "date": fmt.format_date(q.created_at),
        "created_at": fmt.format_datetime(q.created_at),
    }

# ============================================================================
# 接口
# ============================================================================

@router.get("/list")
async def list_quotes(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Quote).where(Quote.user_id == user.id).order_by(Quote.created_at.desc()).limit(50)
    if status:
        stmt = stmt.where(Quote.status == status)
    rows = (await db.scalars(stmt)).all()
    views = [await _quote_view(q, db) for q in rows]
    return success(data=views)

@router.post("/generate")
async def generate_quote(
    payload: QuoteCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw_config = payload.config or {}
    raw_skus = raw_config.get("skus") or []
    if not raw_skus:
        raise HTTPException(status_code=400, detail="至少需要选择一款产品")

 # 1) 提取 SKU 列表，批量查产品目录拿到权威数据
    sku_list = [s["sku"] for s in raw_skus if isinstance(s, dict) and s.get("sku")]
    catalog = await _fetch_products_by_skus(db, sku_list)

 # 2) 校验：所有 SKU 必须来自产品目录
    missing = [s for s in sku_list if s not in catalog]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"以下 SKU 不在产品目录中：{', '.join(missing)}",
        )

 # 3) 构造标准 skus 数组（price/name/image 全部来自产品目录）
    skus = []
    for s in raw_skus:
        if not isinstance(s, dict):
            continue
        catalog_sku = catalog.get(s["sku"])
        if catalog_sku:
            skus.append(_build_sku_line(s["sku"], int(s.get("qty", 1)), catalog))

 # 4) 构造标准化 config（保存到数据库）
    install_items = raw_config.get("install_items") or []
    custom_installs = raw_config.get("custom_installs") or []
    normalized_config = {
        "skus": skus,
        "install_items": install_items,
        "custom_installs": custom_installs,
    }

 # 5) 金额计算
    amount_detail, total = calc_quote(normalized_config)

 # 6) 落库
    quote = Quote(
        quote_no=f"Q{int(time.time())}",
        user_id=user.id,
        customer_name=payload.customer_name or "",
        config=normalized_config,
        amount_detail=amount_detail,
        total_amount=total,
        status="pending_confirm",
        remark=payload.remark or "",
    )
    db.add(quote)
    await db.commit()
    await db.refresh(quote)
    return success(data=await _quote_view(quote, db), message="报价已生成（待确认）")

@router.get("/{quote_id}")
async def get_quote(
    quote_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quote = await _resolve_quote(db, quote_id, user.id)
    return success(data=await _quote_view(quote, db))

@router.get("/{quote_id}/export")
async def export_quote(
    quote_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quote = await _resolve_quote(db, quote_id, user.id)
    view = await _quote_view(quote, db)
    pdf_bytes = generate_quote_pdf(view)
    fname = f"奥能充电_报价单_{quote.quote_no}.pdf"
    import urllib.parse
    encoded = urllib.parse.quote(fname)
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{encoded}",
        "Cache-Control": "no-store",
    }
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)

@router.patch("/{quote_id}/status")
async def update_quote_status(
    quote_id: str,
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """状态流转：pending_confirm → confirmed → completed。

    请求体: {"status": "confirmed"} 或 {"status": "completed"}
    """
    quote = await _resolve_quote(db, quote_id, user.id)

    new_status = body.get("status", "")
    ALLOWED = {"pending_confirm", "confirmed", "completed"}
    if new_status not in ALLOWED:
        raise HTTPException(400, f"非法状态：{new_status}，允许值：{ALLOWED}")

 # 简单状态机：不能跳过或回退
    ORDER = ["pending_confirm", "confirmed", "completed"]
    cur_idx = ORDER.index(quote.status) if quote.status in ORDER else -1
    new_idx = ORDER.index(new_status) if new_status in ORDER else -1
    if new_idx <= cur_idx:
        raise HTTPException(400, f"状态不能从 {quote.status} 回退到 {new_status}")

    quote.status = new_status
    await db.commit()
    await db.refresh(quote)
    return success(data={"id": quote.id, "status": quote.status}, message="状态已更新")

@router.put("/{quote_id}")
async def update_quote(
    quote_id: str,
    body: QuoteUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """编辑报价单（客户名称 / 备注 / 产品 SKU 配置）。

    部分更新：只更新请求体里非 None 的字段。
    - customer_name / remark: 直接覆盖
    - config: 更新后自动用确定性引擎重新计算 amount_detail + total_amount

    不可编辑字段: quote_no / user_id / status（状态流转用 PATCH /status）
    """
    quote = await _resolve_quote(db, quote_id, user.id)
    updated_fields: list[str] = []

    if body.customer_name is not None:
        name = body.customer_name.strip()
        if len(name) > 128:
            raise HTTPException(400, "客户名称过长（>128 字符）")
        quote.customer_name = name
        updated_fields.append("customer_name")

    if body.remark is not None:
        quote.remark = body.remark.strip()
        updated_fields.append("remark")

    if body.config is not None:
        new_config = body.config
        skus = new_config.get("skus") or []
        if not skus:
            raise HTTPException(400, "报价项目不能为空（至少 1 款充电桩）")
        quote.config = new_config
 # 自动重算金额
        amount_detail, total_amount = calc_quote(new_config)
        quote.amount_detail = amount_detail
        quote.total_amount = total_amount
        updated_fields.extend(["config", "amount_detail", "total_amount"])

    if not updated_fields:
        return success(message="无变更")

    await db.commit()
    await db.refresh(quote)
    logger.info("报价单已更新 no=%s fields=%s", quote.quote_no, updated_fields)
    return success(
        data={
            "id": quote.id,
            "quote_no": quote.quote_no,
            "customer_name": quote.customer_name,
            "config": quote.config,
            "amount_detail": quote.amount_detail,
            "total_amount": quote.total_amount,
            "remark": quote.remark,
            "updated_fields": updated_fields,
        },
        message="报价单已更新",
    )

@router.delete("/{quote_id}")
async def delete_quote(
    quote_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quote = await _resolve_quote(db, quote_id, user.id)
    await db.delete(quote)
    await db.commit()
    return success(message=f"报价单 {quote.quote_no} 已删除")
