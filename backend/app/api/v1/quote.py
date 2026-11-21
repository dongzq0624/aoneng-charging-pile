"""报价中心接口：报价生成（确定性引擎）、查询、导出。

路径与前端 src/api/quote.ts 对齐：
  GET  /quote/list           列表
  POST /quote/generate       生成
  GET  /quote/{quote_id}     详情
  GET  /quote/{quote_id}/export  导出 PDF（骨架）
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import formatters as fmt
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.response import success
from app.models.db.quote import Quote
from app.models.db.user import User
from app.models.schemas.quote import QuoteCreateRequest
from app.services.quote_engine import calc_quote

router = APIRouter(prefix="/quote", tags=["报价中心"])


def _quote_view(q: Quote) -> dict:
    cfg = q.config or {}
    items = cfg.get("items", []) if isinstance(cfg, dict) else []
    return {
        "id": q.id,
        "no": q.quote_no,
        "status": fmt.quote_status_label(q.status),
        "status_code": q.status,
        "customer": q.customer_name,
        "config": items,
        "config_raw": q.config,
        "amount": round(q.total_amount / 100, 2),
        "amount_detail": q.amount_detail,
        "remark": q.remark,
        "date": fmt.format_date(q.created_at),
        "created_at": fmt.format_datetime(q.created_at),
    }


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
    return success(data=[_quote_view(q) for q in rows])


@router.post("/generate")
async def generate_quote(
    payload: QuoteCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    amount_detail, total = calc_quote(payload.config)
    quote = Quote(
        quote_no=f"Q{int(time.time())}",
        user_id=user.id,
        customer_name=payload.customer_name,
        config=payload.config,
        amount_detail=amount_detail,
        total_amount=total,
        status="pending_confirm",
        remark=payload.remark,
    )
    db.add(quote)
    await db.commit()
    await db.refresh(quote)
    return success(data=_quote_view(quote), message="报价已生成（待确认）")


@router.get("/{quote_id}")
async def get_quote(
    quote_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quote = await db.get(Quote, quote_id)
    if not quote:
        raise NotFoundError("报价单不存在")
    return success(data=_quote_view(quote))


@router.get("/{quote_id}/export")
async def export_quote(
    quote_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quote = await db.get(Quote, quote_id)
    if not quote:
        raise NotFoundError("报价单不存在")
    # 骨架：生产环境调用 tasks/pdf_gen 异步生成并返回下载链接
    return success(data={"quote_no": quote.quote_no, "pdf_url": ""}, message="报价单导出任务已提交（骨架）")
