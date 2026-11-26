"""全局时区与时间格式工具。

统一策略：
  - 全局使用东八区（Asia/Shanghai, UTC+8）
  - naive datetime 一律视为东八区本地时间
  - 序列化输出标准 ISO 8601 格式，带 +08:00 偏移量
  - 前端 dayjs 设置 tz('Asia/Shanghai') 自动解析

避免的坑：
  - 不要用 datetime.utcnow()（Python 3.12 已 deprecated）
  - 不要在 format 输出里手动 +8 小时（容易搞反方向或重复加）
  - 不要拼接 Z（Z = UTC+0，东八区不适用）
"""
from __future__ import annotations

import datetime as _dt
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

# 东八区：Asia/Shanghai（Python 3.9+ zoneinfo，不依赖 pytz）
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
CST_OFFSET = timezone(timedelta(hours=8))


def now() -> datetime:
    """东八区 aware 的当前时间（替换所有 datetime.now()）。

    返回的 datetime 带 tzinfo=Asia/Shanghai，序列化时 ORJSON 会自动输出
    带 +08:00 的 ISO 8601 格式。
    """
    return datetime.now(SHANGHAI_TZ)


def to_shanghai(dt: datetime | None) -> datetime | None:
    """把任意 datetime 安全转换为东八区 aware datetime。

    - naive → 当作东八区本地时间，补上 tzinfo
    - UTC aware → 转为东八区
    - 其他时区 → 转为东八区
    - None → None
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        # naive，默认当作东八区（MySQL +08:00 会话存的就是本地时间）
        return dt.replace(tzinfo=SHANGHAI_TZ)
    return dt.astimezone(SHANGHAI_TZ)


def format_iso(dt: datetime | None) -> str | None:
    """序列化为标准 ISO 8601 东八区字符串（给前端 JSON 用）。

    例：2026-11-24T15:30:00+08:00
    """
    converted = to_shanghai(dt)
    if converted is None:
        return None
    return converted.isoformat()


def format_display(dt: datetime | None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """人类可读格式（日志、错误消息等）。

    默认 YYYY-MM-DD HH:mm:ss，东八区。
    """
    converted = to_shanghai(dt)
    if converted is None:
        return ""
    return converted.strftime(fmt)
