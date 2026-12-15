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


async def _migrate_add_missing_columns() -> None:
    """给已存在的 MySQL 表补缺失列（幂等，SQLite 不走这里）。

    原理：遍历 Base.metadata 所有表，对每张表先 SHADOW COLUMNS 拿 DB 实际列名，
    对比 ORM 模型声明列，给缺失的发 ALTER TABLE <table> ADD COLUMN <col> <type>。

    修的就是 User.must_change_password 这类"ORM 加了字段但老表没有"导致的 1054 Unknown column。
    手动部署无 Alembic，这个函数当轻量 migration 用。
    """
    from sqlalchemy import text

    added_total = 0
    async with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            table_name = table.name
            # ① 先查表是否存在（create_all 刚建完可能还没 COMMIT？但在同一个 begin 里应该 OK）
            #    用 INFORMATION_SCHEMA 查（MySQL 专用）
            try:
                exists_row = (await conn.execute(
                    text("SELECT COUNT(*) FROM information_schema.tables "
                         "WHERE table_schema = DATABASE() AND table_name = :tn"),
                    {"tn": table_name},
                )).scalar_one()
                if exists_row == 0:
                    continue  # 刚 create_all 建的新表，列全有，跳过
            except Exception:
                continue

            # ② 查 DB 实际列
            db_cols = set((await conn.execute(
                text("SELECT column_name FROM information_schema.columns "
                     "WHERE table_schema = DATABASE() AND table_name = :tn"),
                {"tn": table_name},
            )).scalars().all())

            # ③ 对比 ORM 声明列
            orm_cols = {c.name for c in table.columns}
            missing = orm_cols - db_cols
            if not missing:
                continue

            # ④ 对每个缺失列发 ALTER TABLE
            for col_name in sorted(missing):
                col = table.columns[col_name]
                # SQLAlchemy 2.x async engine 要拿 sync_engine 才有 dialect
                dialect = engine.sync_engine.dialect
                col_type_sql = str(col.type.compile(dialect=dialect))
                # nullable + default 子句
                nullable_sql = "" if col.nullable else " NOT NULL"
                default = col.default
                default_sql = ""
                if default is not None and hasattr(default, "arg"):
                    arg = default.arg
                    if isinstance(arg, bool):
                        default_sql = f" DEFAULT {1 if arg else 0}"
                    elif isinstance(arg, (int, float)):
                        default_sql = f" DEFAULT {arg}"
                    elif isinstance(arg, str):
                        escaped = arg.replace("'", "''")
                        default_sql = f" DEFAULT '{escaped}'"
                ddl = (
                    f"ALTER TABLE `{table_name}` "
                    f"ADD COLUMN `{col_name}` {col_type_sql}{nullable_sql}{default_sql}"
                )
                try:
                    await conn.execute(text(ddl))
                    logger.info("[Migrate] 补列 OK table={} col={} ddl={}",
                                table_name, col_name, ddl[:120])
                    added_total += 1
                except Exception as exc:  # noqa: BLE001
                    # 并发部署时可能另一个实例已经加了（Duplicate column name），静默跳过
                    err_msg = str(exc)
                    if "Duplicate column name" in err_msg or "1060" in err_msg:
                        logger.debug("[Migrate] 列已存在（并发部署）table={} col={}", table_name, col_name)
                    else:
                        logger.warning("[Migrate] 补列失败 table={} col={} error={}",
                                       table_name, col_name, err_msg[:200])
    if added_total > 0:
        logger.info("[Migrate] 共补 {} 个缺失列（幂等，可重复运行）", added_total)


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

    # ★ 补缺失列（2026-12-15）：create_all 不会给已存在的表 ADD COLUMN。
    # User.must_change_password 等新增列在老 MySQL 表上不存在，导致 SELECT 1054 Unknown column。
    # 遍历所有 ORM 模型，对比 DB 实际列 vs ORM 声明列，给缺失的发 ALTER TABLE ADD COLUMN。
    # SQLite（测试）不走这里 — 测试用临时 SQLite 文件 create_all 就建全了。
    if not settings.is_sqlite:
        await _migrate_add_missing_columns()

 # 知识库默认分类（幂等，独立于演示数据 seed）
    try:
        from app.core.seed import seed_categories

        await seed_categories()
    except Exception as e:  # noqa: BLE001
        logger.error("知识库分类初始化失败（不影响启动）: {}", e)

 # 种子管理员：密码优先取 SEED_ADMIN_PASSWORD 环境变量（R1 默认凭据治理）
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select

        from app.core.security import hash_password

        existing = await session.scalar(select(User).where(User.username == "admin"))
        if not existing:
            injected_pwd = settings.SEED_ADMIN_PASSWORD.strip()
            is_prod = settings.APP_ENV.lower() == "prod"
            if injected_pwd:
                admin_pwd = injected_pwd
                must_change = False
            elif is_prod:
                # 生产环境禁止兜底默认密码：跳过账号创建，等待运维通过环境变量注入
                logger.error(
                    "生产环境未配置 SEED_ADMIN_PASSWORD，跳过创建默认 admin 账号；"
                    "请配置环境变量后重启，或通过运维流程手动创建管理员"
                )
                admin_pwd = None
            else:
                admin_pwd = "123456"
                must_change = True
                logger.warning(
                    "未配置 SEED_ADMIN_PASSWORD，开发环境使用默认密码创建 admin（已标记首登强制改密）"
                )
            if admin_pwd:
                admin = User(
                    username="admin",
                    name="系统管理员",
                    password_hash=hash_password(admin_pwd),
                    role="admin",
                    permissions=["*"],
                    is_active=True,
                    must_change_password=must_change,
                )
                session.add(admin)
                await session.commit()
                logger.info("已初始化种子账号: admin（must_change_password={}）", must_change)

 # 演示数据（幂等：已存在则跳过）；生产环境不植入演示数据
    if settings.APP_ENV.lower() != "prod":
        from app.core.seed import seed_all

        try:
            await seed_all()
        except Exception as e:  # noqa: BLE001
            logger.error("演示数据 seed 失败（不影响启动）: {}", e)
    else:
        logger.info("生产环境跳过演示数据 seed")
