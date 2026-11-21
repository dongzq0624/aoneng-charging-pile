"""内置工具集（方案 6.3）。仅暴露已注册工具，未知工具调用直接拦截（防幻觉）。"""
from __future__ import annotations

from app.agent.tools import install, order, product, quote, ticket, transfer as transfer_tool
from app.core.exceptions import BizError
from app.core.logging import get_logger

logger = get_logger(__name__)

# 工具白名单
_REGISTRY = {
    "query_product": product.query_product,
    "install_evaluate": install.evaluate,
    "query_order": order.query_order,
    "generate_quote": quote.generate,
    "create_ticket": ticket.create,
    "transfer_human": transfer_tool.transfer,
}


async def dispatch(tool_name: str, args: dict) -> dict:
    """调度工具：白名单外直接拦截。"""
    fn = _REGISTRY.get(tool_name)
    if fn is None:
        raise BizError(f"未知工具调用被拦截: {tool_name}", code=4001)
    logger.info("调用工具: {} args={}", tool_name, args)
    return await fn(args)


__all__ = ["dispatch"]
