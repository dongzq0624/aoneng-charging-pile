"""IoT / 订单 外部系统适配（带缓存，方案 11.1）。"""
from __future__ import annotations

from app.core.logging import get_logger

logger = get_logger(__name__)


async def query_order(order_no: str) -> dict:
    """查询订单/施工进度。对接外部系统，设超时熔断；骨架返回 mock。"""
    # TODO: 对接 ERP/CRM，加 Redis 缓存与超时降级
    return {
        "order_no": order_no,
        "status": "processing",
        "progress": 60,
        "current_step": "设备配送中",
        "next_step": "上门安装预约",
        "source": "mock",
    }


async def query_device_status(device_sn: str) -> dict:
    """查询充电桩实时状态/故障码（V1.1 对接 IoT 平台）。"""
    return {"device_sn": device_sn, "online": True, "fault_code": None, "source": "mock"}
