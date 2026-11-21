"""提示词版本管理 / 灰度 / 回滚 / A/B（方案 8.2）。

提示词存 MySQL，在线编辑无需重启；每次修改生成新版本，支持灰度与回滚。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.llm.prompts.default import BUILTIN_PROMPTS
from app.models.db.prompt import Prompt

logger = get_logger(__name__)


async def get_prompt(db: AsyncSession, key: str) -> str:
    """获取当前生效提示词：优先 DB 激活版本，回退内置兜底。"""
    row = await db.scalar(
        select(Prompt).where(Prompt.key == key, Prompt.is_active.is_(True)).order_by(Prompt.version.desc())
    )
    if row and row.content:
        return row.content
    return BUILTIN_PROMPTS.get(key, "")
