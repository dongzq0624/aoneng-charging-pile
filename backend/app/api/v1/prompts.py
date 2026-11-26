"""Prompt 模板管理 API（v2 热更新版本）。

提供：列表查看 / 在线编辑 / 保存新版本并激活 / 回滚历史版本。
保存时 PromptManager.save_prompt() 会 publish Redis Pub/Sub → 所有进程清本地缓存 → 立即生效。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_roles
from app.core.database import AsyncSessionLocal, get_db
from app.models.db.prompt import Prompt
from app.models.db.user import User
from sqlalchemy import select

router = APIRouter(prefix="/prompts", tags=["Prompt 管理"])


class PromptSaveRequest(BaseModel):
    key: str = Field(..., max_length=64, description="模板 key（与 intent 对齐）")
    content: str = Field(..., min_length=10, description="模板内容，需包含 {context} / {query} 占位符")
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    activate: bool = Field(default=True, description="是否立即激活新版本")


@router.get("")
async def list_prompts(
    user: User = Depends(require_roles("admin", "运营")),
    db=Depends(get_db),
):
    """列出所有模板 key 的当前激活版本 + 是否有 DB 覆盖。"""
    from app.llm.prompt_manager import list_prompts as _list

    data = await _list(db)
    return {"code": 0, "data": data}


@router.post("")
async def save_prompt(
    body: PromptSaveRequest,
    user: User = Depends(require_roles("admin")),
):
    """保存新版本 prompt + 可选激活。立即生效（PromptManager 自动 publish 清缓存）。"""
    from app.llm.prompt_manager import save_prompt as _save

    # 校验占位符
    if "{context}" not in body.content or "{query}" not in body.content:
        raise HTTPException(status_code=400, detail="模板必须包含 {context} 和 {query} 占位符")

    async with AsyncSessionLocal() as db:
        row = await _save(
            db=db,
            key=body.key,
            content=body.content,
            name=body.name,
            description=body.description,
            activate=body.activate,
        )
    return {
        "code": 0,
        "message": "已保存并发布热更新",
        "data": {"key": row.key, "version": row.version, "is_active": row.is_active},
    }


@router.get("/{key}/versions")
async def list_versions(
    key: str,
    user: User = Depends(require_roles("admin")),
    db=Depends(get_db),
):
    """查看某个 key 的所有历史版本。"""
    rows = (await db.scalars(
        select(Prompt).where(Prompt.key == key).order_by(Prompt.version.desc())
    )).all()
    return {
        "code": 0,
        "data": [
            {
                "id": r.id, "version": r.version, "name": r.name,
                "is_active": r.is_active, "gray_percent": r.gray_percent,
                "description": r.description, "created_at": str(r.created_at) if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/{key}/activate/{version}")
async def activate_version(
    key: str,
    version: int,
    user: User = Depends(require_roles("admin")),
):
    """手动激活某个历史版本（回滚）。"""
    from sqlalchemy import update as _update
    from app.llm.prompt_manager import notify_prompt_changed

    async with AsyncSessionLocal() as db:
        target = await db.scalar(
            select(Prompt).where(Prompt.key == key, Prompt.version == version)
        )
        if not target:
            raise HTTPException(status_code=404, detail=f"{key} v{version} 不存在")
        # 全部下线
        await db.execute(
            _update(Prompt).where(Prompt.key == key).values(is_active=False, gray_percent=0)
        )
        # 目标激活
        target.is_active = True
        target.gray_percent = 100
        await db.commit()
    await notify_prompt_changed(key)
    return {"code": 0, "message": f"已激活 {key} v{version}"}
