"""首页大屏统计接口：统计卡片 + 4 个图表数据。

图表历史数据来自 sys_dashboard_stat 快照表（seed 初始化），
实时指标可在此叠加即时聚合。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.response import success
from app.models.db.dashboard import DashboardStat
from app.models.db.user import User

router = APIRouter(prefix="/dashboard", tags=["首页大屏"])


@router.get("/stats")
async def dashboard_stats(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = await db.scalars(select(DashboardStat))
    snap = {r.stat_key: r.stat_value for r in rows}
    return success(
        data={
            "statCards": snap.get("stat_cards", []),
            "trend": snap.get("trend", {}),
            "intent": snap.get("intent", []),
            "hit": snap.get("hit", {}),
            "ticket": snap.get("ticket", []),
        }
    )
