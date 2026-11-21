"""前端展示格式化辅助：状态枚举 → 中文、时间友好显示、分类配色等。

集中管理后端存储值（英文枚举）到前端展示值（中文）的映射，避免散落在各路由。
"""
from __future__ import annotations

from datetime import datetime, timedelta

# ---- 工单 ----
TICKET_STATUS_MAP = {
    "pending": "待处理",
    "processing": "处理中",
    "resolved": "已完成",
    "closed": "已取消",
}
TICKET_TYPE_MAP = {
    "install": "安装",
    "after_sales": "报修",
    "complaint": "投诉",
}

# ---- 报价 ----
QUOTE_STATUS_MAP = {
    "draft": "草稿",
    "pending_confirm": "待确认",
    "confirmed": "已确认",
    "resolved": "已完成",
    "expired": "已失效",
    "closed": "已取消",
}

# ---- 知识库 ----
KB_STATUS_MAP = {
    "ready": "已完成",
    "done": "已完成",
    "processing": "处理中",
    "pending": "处理中",
    "failed": "失败",
}

# ---- 知识库分类 → 图标配色（与前端 knowledge 页 color 字段对齐）----
CATEGORY_COLOR_MAP = {
    "产品说明": "#00c48c",
    "产品说明书": "#00c48c",
    "技术文档": "#1677ff",
    "帮助中心": "#13c2c2",
    "安装指南": "#722ed1",
    "故障码手册": "#fa8c16",
    "服务条款": "#eb2f96",
    "未分类": "#8c8c8c",
}


def map_value(mapping: dict, key: str | None, default: str = "") -> str:
    if not key:
        return default
    return mapping.get(key, key)


def ticket_status_label(status: str | None) -> str:
    return map_value(TICKET_STATUS_MAP, status, "未知")


def ticket_type_label(t: str | None) -> str:
    return map_value(TICKET_TYPE_MAP, t, "其他")


def quote_status_label(status: str | None) -> str:
    return map_value(QUOTE_STATUS_MAP, status, "未知")


def kb_status_label(status: str | None) -> str:
    return map_value(KB_STATUS_MAP, status, "处理中")


def category_color(category: str | None) -> str:
    return CATEGORY_COLOR_MAP.get(category or "", "#13c2c2")


def format_time(dt: datetime | None) -> str:
    """会话列表/工单卡片的友好时间：今天 HH:MM / 昨天 / 周X / MM-DD。"""
    if not dt:
        return ""
    now = datetime.now()
    today = now.date()
    d = dt.date()
    if d == today:
        return dt.strftime("%H:%M")
    if d == today - timedelta(days=1):
        return "昨天"
    if (today - d).days < 7:
        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        return weekdays[d.weekday()]
    return dt.strftime("%m-%d")


def format_date(dt: datetime | None) -> str:
    if not dt:
        return ""
    return dt.strftime("%Y-%m-%d")


def format_datetime(dt: datetime | None) -> str:
    if not dt:
        return ""
    return dt.strftime("%Y-%m-%d %H:%M")
