"""MySQL（dev 用 SQLite）异步连接与会话工厂。

SQLAlchemy 2.0 async 风格。经验教训：按非主键字段查询统一用 select(...).where(...) + scalar_one_or_none()，
不要用 session.get()（get 仅支持主键）。
"""
from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_connect_args = {}
if settings.is_sqlite:
 # aiosqlite 需禁用同线程限制以配合事件循环
    _connect_args = {"check_same_thread": False}
else:
 # MySQL 会话强制东八区时间
    _connect_args = {
        "init_command": "SET time_zone='+08:00';",
    }

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    future=True,
    connect_args=_connect_args,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""

    pass

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：注入异步 DB 会话。"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise

def _enable_sqlite_fk():
    """SQLite 启用外键约束。"""
    from sqlalchemy import event

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_pragma_on_connect(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

async def init_db() -> None:
    """应用启动时建表 + 初始化种子数据（admin 账号）。

    生产环境应使用 Alembic 迁移，此处仅用于骨架开箱即用。
    """
    if settings.is_sqlite:
        _enable_sqlite_fk()

 # 延迟导入全部模型，确保注册到 Base.metadata 后再建表
    __import__("app.models.db")
    from app.models.db.user import User

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

 # 知识库默认分类（幂等，独立于演示数据 seed）
    try:
        from app.core.seed import seed_categories

        await seed_categories()
    except Exception as e:  # noqa: BLE001
        logger.error("知识库分类初始化失败（不影响启动）: {}", e)

 # 种子：默认管理员 admin / 123456
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select

        from app.core.security import hash_password

        existing = await session.scalar(select(User).where(User.username == "admin"))
        if not existing:
            admin = User(
                username="admin",
                name="系统管理员",
                password_hash=hash_password("123456"),
                role="admin",
                permissions=["*"],
                is_active=True,
            )
            session.add(admin)
            await session.commit()
            logger.info("已初始化种子账号: admin / 123456")

 # 演示数据（幂等：已存在则跳过）
    from app.core.seed import seed_all

    try:
        await seed_all()
    except Exception as e:  # noqa: BLE001
        logger.error("演示数据 seed 失败（不影响启动）: {}", e)
