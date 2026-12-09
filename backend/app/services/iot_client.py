"""IoT 外部系统适配（带缓存，方案 11.1）。"""
from __future__ import annotations

from app.core.logging import get_logger

logger = get_logger(__name__)

async def query_device_status(device_sn: str) -> dict:
    """查询充电桩实时状态/故障码。"""
    return {"device_sn": device_sn, "online": True, "fault_code": None, "source": "mock"}
