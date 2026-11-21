"""Pytest 全局夹具：隔离测试数据库 + 异步客户端。"""
from __future__ import annotations

import pathlib
import tempfile

# 测试用独立 SQLite 文件，必须在导入 app 之前设置；as_posix 避免 Windows 反斜杠问题
_tmp_db = pathlib.Path(tempfile.gettempdir()) / "aoneng_test.db"
if _tmp_db.exists():
    _tmp_db.unlink()
import os
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp_db.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-secret"

import pytest_asyncio  # noqa: E402
from httpx import AsyncClient, ASGITransport  # noqa: E402

from app.core.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture
async def client():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
