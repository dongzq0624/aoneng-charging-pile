"""工单中心接口：工单创建（写操作，需人审确认）、流转、查询。

路径与前端 src/api/ticket.ts 对齐：
  GET    /tickets              列表（前端按 status 分组渲染看板）
  POST   /tickets              创建
  GET    /tickets/{ticket_id}  详情
  POST   /tickets/{ticket_id}/transfer  转派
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
from app.models.db.ticket import Ticket
from app.models.db.user import User
from app.models.schemas.ticket import TicketCreateRequest

router = APIRouter(tags=["工单中心"])


def _ticket_view(t: Ticket, handler_name: str) -> dict:
    return {
        "id": t.ticket_no,
        "ticket_no": t.ticket_no,
        "type": fmt.ticket_type_label(t.type),
        "title": t.title,
        "desc": t.description,
        "status": fmt.ticket_status_label(t.status),
        "status_code": t.status,
        "priority": t.priority,
        "assignee": handler_name or "未分配",
        "time": fmt.format_time(t.created_at),
        "created_at": fmt.format_datetime(t.created_at),
    }


@router.get("/tickets")
async def list_tickets(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Ticket).order_by(Ticket.created_at.desc()).limit(100)
    if status:
        stmt = stmt.where(Ticket.status == status)
    rows = (await db.scalars(stmt)).all()

    # 批量查处理人姓名
    handler_ids = {t.handler_id for t in rows if t.handler_id}
    name_map: dict[int, str] = {}
    if handler_ids:
        users = await db.scalars(select(User).where(User.id.in_(handler_ids)))
        name_map = {u.id: u.name for u in users}

    return success(data=[_ticket_view(t, name_map.get(t.handler_id or 0, "")) for t in rows])


@router.post("/tickets")
async def create_ticket(
    payload: TicketCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = Ticket(
        ticket_no=f"T{int(time.time())}",
        user_id=user.id,
        **payload.model_dump(),
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    return success(data=_ticket_view(ticket, ""), message="工单已创建")


@router.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = await db.scalar(select(Ticket).where(Ticket.ticket_no == ticket_id))
    if not ticket:
        raise NotFoundError("工单不存在")
    handler_name = ""
    if ticket.handler_id:
        u = await db.get(User, ticket.handler_id)
        handler_name = u.name if u else ""
    return success(data=_ticket_view(ticket, handler_name))


@router.post("/tickets/{ticket_id}/transfer")
async def transfer_ticket(
    ticket_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = await db.scalar(select(Ticket).where(Ticket.ticket_no == ticket_id))
    if not ticket:
        raise NotFoundError("工单不存在")
    # 骨架：转派仅记录，生产环境走 Agent human_confirm 节点
    ticket.status = payload.get("status", ticket.status)
    await db.commit()
    return success(message="工单已转派")
