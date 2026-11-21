"""系统设置接口：提示词管理、系统配置、用户列表。

路径与前端 src/api/system.ts 对齐：
  GET  /system/config     获取配置
  POST /system/config     保存配置（骨架）
  GET  /system/prompts    提示词列表（每个 key 最新版本）
  POST /system/prompts    新增提示词（骨架）
  PUT  /system/prompts/{id}  更新提示词
  GET  /system/users      用户列表
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import formatters as fmt
from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.response import success
from app.models.db.prompt import Prompt
from app.models.db.user import User
from app.models.schemas.system import PromptOut, PromptUpdateRequest

router = APIRouter(prefix="/system", tags=["系统设置"])

# RAG 检索默认参数（生产环境应落库配置化，骨架先用默认值）
DEFAULT_RAG_CONFIG = {
    "rejectThreshold": 0.3,
    "topK": 5,
    "hybrid": True,
    "rerank": True,
}


@router.get("/config")
async def get_config(user: User = Depends(get_current_user)):
    return success(
        data={
            "model": settings.DEEPSEEK_CHAT_MODEL,
            "embedding": settings.EMBEDDING_MODEL,
            "reranker": settings.RERANKER_MODEL,
            **DEFAULT_RAG_CONFIG,
        }
    )


@router.post("/config")
async def save_config(payload: dict, user: User = Depends(get_current_user)):
    # 骨架：配置应持久化到 sys_config 表；此处仅回显确认
    return success(data={**DEFAULT_RAG_CONFIG, **payload}, message="系统配置已保存（骨架）")


@router.get("/prompts")
async def list_prompts(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.scalars(select(Prompt).order_by(Prompt.key, Prompt.version.desc()))
    ).all()
    # 每个 key 只返回最新（最高 version）的一条
    seen: set[str] = set()
    data = []
    for p in rows:
        if p.key in seen:
            continue
        seen.add(p.key)
        data.append(
            {
                "id": p.id,
                "key": p.key,
                "name": p.name,
                "version": p.version,
                "content": p.content,
                "description": p.description,
                "updatedAt": fmt.format_datetime(p.updated_at),
                "is_active": p.is_active,
                "gray_percent": p.gray_percent,
            }
        )
    return success(data=data)


@router.post("/prompts")
async def create_prompt(
    payload: dict, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    # 骨架：新增提示词（版本化应查询同 key 最大 version + 1）
    key = payload.get("key", "custom")
    existing = await db.scalar(
        select(Prompt).where(Prompt.key == key).order_by(Prompt.version.desc())
    )
    next_version = (existing.version + 1) if existing else 1
    prompt = Prompt(
        key=key,
        version=next_version,
        name=payload.get("name", key),
        content=payload.get("content", ""),
        gray_percent=int(payload.get("gray_percent", 100)),
        is_active=True,
        description=payload.get("description", ""),
    )
    db.add(prompt)
    await db.commit()
    await db.refresh(prompt)
    return success(data=PromptOut.model_validate(prompt).model_dump(mode="json"), message="提示词已新增")


@router.put("/prompts/{prompt_id}")
async def update_prompt(
    prompt_id: int,
    payload: PromptUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    prompt = await db.get(Prompt, prompt_id)
    if not prompt:
        raise NotFoundError("提示词不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(prompt, k, v)
    await db.commit()
    await db.refresh(prompt)
    return success(data=PromptOut.model_validate(prompt).model_dump(mode="json"), message="提示词已更新")


@router.get("/users")
async def list_users(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (await db.scalars(select(User).order_by(User.id))).all()
    return success(
        data=[
            {"id": u.id, "username": u.username, "name": u.name, "role": u.role, "is_active": u.is_active}
            for u in rows
        ]
    )
