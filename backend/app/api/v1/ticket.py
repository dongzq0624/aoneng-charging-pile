"""工单中心 API — 完整 CRUD + 状态流转 + 评论 + 附件 + 操作日志。

路由清单：
  GET    /tickets                    列表（分页 + 筛选 + 搜索）
  POST   /tickets                    创建
  GET    /tickets/stats              看板统计（各状态数量 + 我的工单）
  GET    /tickets/{ticket_no}        详情（含评论/附件/日志）
  PUT    /tickets/{ticket_no}        编辑
  POST   /tickets/{ticket_no}/assign 转派 / 分配处理人
  POST   /tickets/{ticket_no}/status  状态流转（接单/解决/关闭/重开）
  DELETE /tickets/{ticket_no}        软删除（admin）
  -- 评论 --
  POST   /tickets/{ticket_no}/comments     发评论 / 回复
  DELETE /tickets/comments/{comment_id}    删评论（仅作者或 admin）
  -- 附件 --
  POST   /tickets/{ticket_no}/attachments  上传附件
  GET    /tickets/attachments/{att_id}/download  下载附件
  DELETE /tickets/attachments/{att_id}    删附件（仅上传者或 admin）
  -- 操作日志 --
  GET    /tickets/{ticket_no}/logs    操作日志（内部用，前端详情面板渲染）
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy import select, func, or_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.core import formatters as fmt
from app.core.database import get_db
from app.core.exceptions import NotFoundError, PermissionError
from app.core.response import success
from app.models.db.ticket import (
    Ticket, TicketComment, TicketAttachment, TicketLog,
)
from app.models.db.user import User
from app.models.schemas.ticket import (
    TICKET_STATUSES, STATUS_TRANSITIONS,
    TicketCreateRequest, TicketUpdateRequest, TicketAssignRequest, TicketStatusRequest,
    TicketCommentCreate,
    TicketOut, TicketDetailOut, TicketListResponse, TicketStatsOut,
    TicketHandlerOut, TicketCommentOut, TicketAttachmentOut, TicketLogOut,
)

router = APIRouter(tags=["工单中心"])

# ===== 辅助 =====

def _ticket_no() -> str:
    """生成工单编号：T + 秒时间戳 + 4 位随机 hex（防并发冲突）。"""
    return f"T{int(time.time())}{uuid.uuid4().hex[:4]}"

async def _get_ticket_or_404(db: AsyncSession, ticket_no: str) -> Ticket:
    t = await db.scalar(select(Ticket).where(Ticket.ticket_no == ticket_no))
    if not t:
        raise NotFoundError("工单不存在")
    return t

async def _ensure_handler_access(ticket: Ticket, user: User, db: AsyncSession) -> None:
    """权限：admin 任意；agent 仅能操作分配给自己的工单；operator 能操作全部。"""
    if user.role == "admin":
        return
    if ticket.handler_id == user.id:
        return
    if user.role == "operator":
        return
    raise PermissionError("无权操作此工单（需先分配给你）")

async def _batch_user_map(db: AsyncSession, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    rows = (await db.scalars(select(User).where(User.id.in_(user_ids)))).all()
    return {u.id: u for u in rows}

def _out_user(u: User | None) -> TicketHandlerOut | None:
    if not u:
        return None
    return TicketHandlerOut(id=u.id, name=u.name or u.username, role=u.role)

def _out_ticket(t: Ticket, users: dict[int, User]) -> TicketOut:
    handler = users.get(t.handler_id) if t.handler_id else None
    return TicketOut(
        id=t.id,
        ticket_no=t.ticket_no,
        type=t.type,
        type_label=fmt.ticket_type_label(t.type),
        title=t.title,
        status=t.status,
        status_label=fmt.ticket_status_label(t.status),
        priority=t.priority,
        handler=_out_user(handler),
        contact=t.contact,
        location=t.location,
        device_info=t.device_info,
        created_at=t.created_at,
        updated_at=t.updated_at,
    )

def _append_log(db: AsyncSession, ticket_id: int, user_id: int | None,
                action: str, note: str = "", detail: dict | None = None) -> None:
    db.add(TicketLog(
        ticket_id=ticket_id, user_id=user_id, action=action,
        note=note, detail=detail,
    ))

# ===== 列表 / 统计 =====

@router.get("/tickets/stats")
async def ticket_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """看板统计 — 各状态总数 + 我的工单数。"""
 # 全量计数
    rows = (await db.execute(
        select(Ticket.status, func.count(Ticket.id))
        .group_by(Ticket.status)
    )).all()
    counts = dict(rows)
 # 我处理中的
    mine = (await db.execute(
        select(Ticket.status, func.count(Ticket.id))
        .where(Ticket.handler_id == user.id)
        .group_by(Ticket.status)
    )).all()
    mine_counts = dict(mine)

    def _c(c): return counts.get(c, 0)
    def _m(c): return mine_counts.get(c, 0)

    return success(data=TicketStatsOut(
        pending=_c("pending"),
        processing=_c("processing"),
        resolved=_c("resolved"),
        closed=_c("closed"),
        total=sum(counts.values()),
        mine_pending=_m("pending"),
        mine_processing=_m("processing"),
        mine_resolved=_m("resolved"),
    ))

@router.get("/tickets")
async def list_tickets(
    status: str | None = Query(None, description="过滤状态：pending/processing/resolved/closed"),
    type: str | None = Query(None),
    priority: str | None = Query(None),
    handler_id: int | None = Query(None),
    keyword: str | None = Query(None, description="搜索 ticket_no / title / description"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """工单列表 — 分页 + 多条件筛选 + 搜索。"""
    ALLOWED_SIZES = {10, 20, 50, 100}
    if size not in ALLOWED_SIZES:
        size = 20

    stmt = select(Ticket)
    count_stmt = select(func.count(Ticket.id))

    if status and status in TICKET_STATUSES:
        stmt = stmt.where(Ticket.status == status)
        count_stmt = count_stmt.where(Ticket.status == status)
    if type and type in {"install", "after_sales", "complaint"}:
        stmt = stmt.where(Ticket.type == type)
        count_stmt = count_stmt.where(Ticket.type == type)
    if priority and priority in {"low", "normal", "high", "urgent"}:
        stmt = stmt.where(Ticket.priority == priority)
        count_stmt = count_stmt.where(Ticket.priority == priority)
    if handler_id is not None:
        stmt = stmt.where(Ticket.handler_id == handler_id)
        count_stmt = count_stmt.where(Ticket.handler_id == handler_id)
 # agent 只能看自己处理中的工单
    if user.role == "agent":
        stmt = stmt.where(Ticket.handler_id == user.id)
        count_stmt = count_stmt.where(Ticket.handler_id == user.id)
    if keyword and keyword.strip():
        k = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(
            Ticket.ticket_no.like(k),
            Ticket.title.like(k),
            Ticket.description.like(k),
        ))
        count_stmt = count_stmt.where(or_(
            Ticket.ticket_no.like(k),
            Ticket.title.like(k),
            Ticket.description.like(k),
        ))

    total = (await db.scalar(count_stmt)) or 0
    stmt = stmt.order_by(
 # 优先级排序：urgent > high > normal > low，再按创建时间倒序
        case(
            (Ticket.priority == "urgent", 0),
            (Ticket.priority == "high", 1),
            (Ticket.priority == "normal", 2),
            (Ticket.priority == "low", 3),
            else_=4,
        ).asc(),
        Ticket.created_at.desc(),
    ).offset((page - 1) * size).limit(size)

    rows = (await db.scalars(stmt)).all()
    handler_ids = {t.handler_id for t in rows if t.handler_id}
    users = await _batch_user_map(db, handler_ids)

    return success(data=TicketListResponse(
        total=total,
        items=[_out_ticket(t, users) for t in rows],
        page=page, size=size,
    ))

# ===== CRUD =====

@router.post("/tickets")
async def create_ticket(
    payload: TicketCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = Ticket(
        ticket_no=_ticket_no(),
        user_id=user.id,
        **payload.model_dump(),
    )
    db.add(ticket)
    await db.flush()

 # agent / operator 创建的工单默认分配给自己
    if not ticket.handler_id and user.role in ("agent", "operator"):
        ticket.handler_id = user.id

    _append_log(db, ticket.id, user.id, "create", note=f"由 {user.name} 创建")
    await db.commit()
    await db.refresh(ticket)

    users = await _batch_user_map(db, {ticket.handler_id} if ticket.handler_id else set())
    return success(data=_out_ticket(ticket, users), message="工单已创建")

@router.get("/tickets/{ticket_no}")
async def get_ticket(
    ticket_no: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = await _get_ticket_or_404(db, ticket_no)
    await _ensure_handler_access(ticket, user, db)

 # 关联查询
    comments = (await db.scalars(
        select(TicketComment).where(TicketComment.ticket_id == ticket.id)
        .order_by(TicketComment.created_at.asc())
    )).all()
    attachments = (await db.scalars(
        select(TicketAttachment).where(TicketAttachment.ticket_id == ticket.id)
        .order_by(TicketAttachment.created_at.desc())
    )).all()
    logs = (await db.scalars(
        select(TicketLog).where(TicketLog.ticket_id == ticket.id)
        .order_by(TicketLog.created_at.desc())
    )).all()

 # 批量用户信息（工单处理人 + 评论者 + 附件上传者 + 日志操作者）
    uids = {ticket.handler_id}
    uids.update(c.user_id for c in comments)
    uids.update(a.user_id for a in attachments)
    uids.update(l.user_id for l in logs if l.user_id)
    uids.discard(None)
    users = await _batch_user_map(db, uids)

    handler = users.get(ticket.handler_id) if ticket.handler_id else None
    detail = TicketDetailOut(
        id=ticket.id,
        ticket_no=ticket.ticket_no,
        type=ticket.type, type_label=fmt.ticket_type_label(ticket.type),
        title=ticket.title, description=ticket.description,
        status=ticket.status, status_label=fmt.ticket_status_label(ticket.status),
        priority=ticket.priority,
        handler=_out_user(handler),
        contact=ticket.contact, location=ticket.location, device_info=ticket.device_info,
        closed_by_id=ticket.closed_by,
        extra=ticket.extra,
        created_at=ticket.created_at, updated_at=ticket.updated_at,
        comments=[TicketCommentOut(
            id=c.id, content=c.content, kind=c.kind,
            user=_out_user(users.get(c.user_id)),
            created_at=c.created_at,
        ) for c in comments],
        attachments=[TicketAttachmentOut(
            id=a.id, filename=a.filename, content_type=a.content_type,
            size_bytes=a.size_bytes, url=f"/api/v1/tickets/attachments/{a.id}/download",
            uploader=_out_user(users.get(a.user_id)),
            created_at=a.created_at,
        ) for a in attachments],
        logs=[TicketLogOut(
            id=l.id, action=l.action, detail=l.detail, note=l.note,
            operator=_out_user(users.get(l.user_id)) if l.user_id else None,
            created_at=l.created_at,
        ) for l in logs],
    )
    return success(data=detail)

@router.put("/tickets/{ticket_no}")
async def update_ticket(
    ticket_no: str,
    payload: TicketUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = await _get_ticket_or_404(db, ticket_no)
    await _ensure_handler_access(ticket, user, db)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return success(data=None, message="无改动")

 # agent 不能改处理人（处理人变更走 assign 接口）
    if "handler_id" in changes and user.role in ("agent",):
        raise PermissionError("坐席不能变更工单处理人，请通过转派操作")

    for k, v in changes.items():
        setattr(ticket, k, v)

    _append_log(db, ticket.id, user.id, "update",
                note=f"更新字段：{', '.join(changes.keys())}",
                detail={"changes": changes})
    await db.commit()
    await db.refresh(ticket)

    users = await _batch_user_map(db, {ticket.handler_id} if ticket.handler_id else set())
    return success(data=_out_ticket(ticket, users), message="工单已更新")

@router.delete("/tickets/{ticket_no}")
async def delete_ticket(
    ticket_no: str,
    user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    """admin 才能删除；普通状态流转用 status 接口。"""
    ticket = await _get_ticket_or_404(db, ticket_no)
    _append_log(db, ticket.id, user.id, "delete", note=f"由管理员 {user.name} 永久删除")
    await db.delete(ticket)
    await db.commit()
    return success(message="工单已删除")

# ===== 状态流转 =====

@router.post("/tickets/{ticket_no}/assign")
async def assign_ticket(
    ticket_no: str,
    payload: TicketAssignRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """转派 / 分配处理人。admin/operator 可任意转派；agent 只能接受分配给自己的。"""
    ticket = await _get_ticket_or_404(db, ticket_no)

 # agent 不能主动转派（只能接受处理自己的工单）
    if user.role == "agent" and payload.handler_id and payload.handler_id != user.id:
        raise PermissionError("坐席只能处理分配给自己的工单")

 # 验证目标用户存在
    if payload.handler_id:
        target = await db.get(User, payload.handler_id)
        if not target:
            raise HTTPException(status_code=400, detail="目标用户不存在")

    old_handler = ticket.handler_id
    ticket.handler_id = payload.handler_id

    _append_log(db, ticket.id, user.id, "assign",
                note=payload.note or f"分配给 user_id={payload.handler_id}",
                detail={"old_handler": old_handler, "new_handler": payload.handler_id})

 # 如果刚分配且当前是 pending，自动接单进入 processing
    if ticket.status == "pending" and ticket.handler_id:
        ticket.status = "processing"
        _append_log(db, ticket.id, user.id, "accept", note="接单进入处理中")

    await db.commit()
    await db.refresh(ticket)
    users = await _batch_user_map(db, {ticket.handler_id} if ticket.handler_id else set())
    return success(data=_out_ticket(ticket, users), message="工单已分配")

@router.post("/tickets/{ticket_no}/status")
async def change_status(
    ticket_no: str,
    payload: TicketStatusRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """状态流转 — 必须符合状态机（见 STATUS_TRANSITIONS）。"""
    ticket = await _get_ticket_or_404(db, ticket_no)
    await _ensure_handler_access(ticket, user, db)

    allowed = STATUS_TRANSITIONS.get(ticket.status, set())
    if payload.target_status not in allowed:
        raise HTTPException(status_code=400, detail=
            f"当前状态 '{ticket.status}' 不能直接流转到 '{payload.target_status}'，"
            f"允许的目标状态：{sorted(allowed)}"
        )

    old_status = ticket.status
    ticket.status = payload.target_status
    if payload.target_status == "closed":
        ticket.closed_by = user.id
    if payload.target_status != "closed":
        ticket.closed_by = None

    _append_log(db, ticket.id, user.id, f"status→{payload.target_status}",
                note=payload.note or f"{old_status} → {payload.target_status}",
                detail={"from": old_status, "to": payload.target_status})
    await db.commit()
    await db.refresh(ticket)
    users = await _batch_user_map(db, {ticket.handler_id} if ticket.handler_id else set())
    return success(data=_out_ticket(ticket, users), message="状态已更新")

# ===== 评论 =====

@router.post("/tickets/{ticket_no}/comments")
async def add_comment(
    ticket_no: str,
    payload: TicketCommentCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = await _get_ticket_or_404(db, ticket_no)
    await _ensure_handler_access(ticket, user, db)

    comment = TicketComment(
        ticket_id=ticket.id,
        user_id=user.id,
        content=payload.content,
        kind=payload.kind,
    )
    db.add(comment)
    _append_log(db, ticket.id, user.id, "comment",
                note=f"添加{payload.kind}评论",
                detail={"comment_id": comment.id})
    await db.commit()
    await db.refresh(comment)

    u = TicketHandlerOut(id=user.id, name=user.name or user.username, role=user.role)
    return success(data=TicketCommentOut(
        id=comment.id, content=comment.content, kind=comment.kind,
        user=u, created_at=comment.created_at,
    ), message="评论已添加")

@router.delete("/tickets/comments/{comment_id}")
async def delete_comment(
    comment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """仅评论作者本人或 admin 可删。"""
    comment = await db.get(TicketComment, comment_id)
    if not comment:
        raise NotFoundError("评论不存在")
    if user.role != "admin" and comment.user_id != user.id:
        raise PermissionError("无权删除此评论")

    _append_log(db, comment.ticket_id, user.id, "delete_comment",
                note=f"删除评论 #{comment.id}")
    await db.delete(comment)
    await db.commit()
    return success(message="评论已删除")

# ===== 附件 =====

# 开发期临时存储（后续接 MinIO）
_ATTACHMENT_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data" / "ticket_attachments"
_ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)

_MAX_ATTACHMENT_MB = 20
_ALLOWED_TYPES = {
    "image/jpeg", "image/png", "image/gif", "image/webp",
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain", "text/csv",
    "application/zip", "application/x-rar-compressed",
}

@router.post("/tickets/{ticket_no}/attachments")
async def upload_attachment(
    ticket_no: str,
    file: UploadFile = File(...),
    comment_id: int | None = Query(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ticket = await _get_ticket_or_404(db, ticket_no)
    await _ensure_handler_access(ticket, user, db)

    content_type = file.content_type or "application/octet-stream"
    if content_type not in _ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型：{content_type}")

 # 读并校验大小
    data = await file.read()
    if len(data) > _MAX_ATTACHMENT_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"文件超过 {_MAX_ATTACHMENT_MB}MB")
    if not data:
        raise HTTPException(status_code=400, detail="文件为空")

    safe_name = file.filename or f"file-{uuid.uuid4().hex[:8]}"
    storage_key = f"{ticket.id}/{uuid.uuid4().hex}_{safe_name}"
    local_path = _ATTACHMENT_DIR / storage_key
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(data)

    attachment = TicketAttachment(
        ticket_id=ticket.id,
        comment_id=comment_id,
        user_id=user.id,
        filename=safe_name,
        content_type=content_type,
        size_bytes=len(data),
        storage_key=storage_key,
    )
    db.add(attachment)
    _append_log(db, ticket.id, user.id, "upload",
                note=f"上传附件 {safe_name}",
                detail={"filename": safe_name, "size": len(data)})
    await db.commit()
    await db.refresh(attachment)

    u = TicketHandlerOut(id=user.id, name=user.name or user.username, role=user.role)
    return success(data=TicketAttachmentOut(
        id=attachment.id, filename=attachment.filename,
        content_type=attachment.content_type, size_bytes=attachment.size_bytes,
        url=f"/api/v1/tickets/attachments/{attachment.id}/download",
        uploader=u, created_at=attachment.created_at,
    ), message="附件已上传")

@router.get("/tickets/attachments/{att_id}/download")
async def download_attachment(
    att_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from fastapi.responses import FileResponse
    att = await db.get(TicketAttachment, att_id)
    if not att:
        raise NotFoundError("附件不存在")
    ticket = await db.get(Ticket, att.ticket_id)
    if not ticket:
        raise NotFoundError("工单不存在")
    await _ensure_handler_access(ticket, user, db)

    local_path = _ATTACHMENT_DIR / att.storage_key
    if not local_path.exists():
        raise NotFoundError("附件文件丢失")

    return FileResponse(
        path=str(local_path),
        filename=att.filename,
        media_type=att.content_type,
    )

@router.delete("/tickets/attachments/{att_id}")
async def delete_attachment(
    att_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """仅上传者或 admin 可删。"""
    att = await db.get(TicketAttachment, att_id)
    if not att:
        raise NotFoundError("附件不存在")
    if user.role != "admin" and att.user_id != user.id:
        raise PermissionError("无权删除此附件")

    local_path = _ATTACHMENT_DIR / att.storage_key
    if local_path.exists():
        try:
            local_path.unlink()
        except Exception:
            pass

    _append_log(db, att.ticket_id, user.id, "delete_attachment",
                note=f"删除附件 {att.filename}")
    await db.delete(att)
    await db.commit()
    return success(message="附件已删除")

# ===== 操作日志（列表） =====

@router.get("/tickets/{ticket_no}/logs")
async def list_ticket_logs(
    ticket_no: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """操作日志 — 详情面板渲染用，不额外分页。"""
    ticket = await _get_ticket_or_404(db, ticket_no)
    await _ensure_handler_access(ticket, user, db)

    logs = (await db.scalars(
        select(TicketLog).where(TicketLog.ticket_id == ticket.id)
        .order_by(TicketLog.created_at.asc())
    )).all()
    uids = {l.user_id for l in logs if l.user_id}
    users = await _batch_user_map(db, uids)

    return success(data=[TicketLogOut(
        id=l.id, action=l.action, detail=l.detail, note=l.note,
        operator=_out_user(users.get(l.user_id)) if l.user_id else None,
        created_at=l.created_at,
    ) for l in logs])
