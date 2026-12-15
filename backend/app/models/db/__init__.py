"""ORM 模型包：导入所有模型以注册到 Base.metadata，供建表/迁移使用。"""
from app.models.db.base import Base, TimestampMixin
from app.models.db.user import User
from app.models.db.session import ChatSession, ChatMessage
from app.models.db.knowledge import (
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeCleanupJob,
    KnowledgeDoc,
    KnowledgeIngestJob,
)
from app.models.db.quote import Quote
from app.models.db.quote_audit import QuoteAuditLog
from app.models.db.product import Product
from app.models.db.install_item import InstallItem
from app.models.db.ticket import Ticket, TicketComment, TicketLog
from app.models.db.prompt import Prompt
from app.models.db.dashboard import DashboardStat
from app.models.db.api_log import ApiLog
from app.models.db.rbac import (
    Department,
    Menu,
    Role,
    RoleCategoryPermission,
    RoleMenu,
    UserDepartment,
    UserRole,
)
from app.models.db.system_config import SystemConfig

__all__ = [
    "Base",
    "TimestampMixin",
    "User",
    "ChatSession",
    "ChatMessage",
    "KnowledgeCategory",
    "KnowledgeDoc",
    "KnowledgeChunk",
    "KnowledgeCleanupJob",
    "KnowledgeIngestJob",
    "Quote",
    "QuoteAuditLog",
    "Product",
    "InstallItem",
    "Ticket",
    "TicketComment",
    "TicketLog",
    "Prompt",
    "DashboardStat",
    "ApiLog",
    "Department",
    "Role",
    "Menu",
    "RoleMenu",
    "UserRole",
    "UserDepartment",
    "RoleCategoryPermission",
    "SystemConfig",
]
