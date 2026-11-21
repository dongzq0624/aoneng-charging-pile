"""v1 路由聚合：挂载各业务模块子路由。"""
from fastapi import APIRouter

from app.api.v1 import auth, chat, dashboard, knowledge, quote, system, ticket

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(dashboard.router)
api_router.include_router(knowledge.router)
api_router.include_router(quote.router)
api_router.include_router(ticket.router)
api_router.include_router(system.router)

__all__ = ["api_router"]
