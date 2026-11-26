from __future__ import annotations

from datetime import datetime, timezone
import uuid

import pytest

from app.core.api_logging import _operation_type, _redact_payload, _safe_name
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.api.v1.system import _format_api_log_time
from app.models.db.api_log import ApiLog
from app.models.db.user import User


@pytest.mark.parametrize(
    ("method", "expected"),
    [("GET", "查询"), ("POST", "新增/提交"), ("PUT", "更新"), ("DELETE", "删除")],
)
def test_operation_type(method, expected):
    assert _operation_type(method) == expected


def test_sensitive_fields_are_redacted_recursively():
    assert not _safe_name("x-api-key")
    assert _redact_payload({
        "username": "operator",
        "password": "do-not-store",
        "nested": [{"access_token": "secret-token"}],
    }) == {
        "username": "operator",
        "password": "***",
        "nested": [{"access_token": "***"}],
    }


def test_api_log_time_is_converted_from_utc_to_china_timezone():
    utc_time = datetime(2026, 11, 23, 7, 50, tzinfo=timezone.utc)

    assert _format_api_log_time(utc_time) == "2026-11-23 15:50"
    assert _format_api_log_time(utc_time.replace(tzinfo=None)) == "2026-11-23 15:50"


@pytest.mark.asyncio
async def test_api_logs_capture_request_and_details(client):
    username = f"audit_{uuid.uuid4().hex[:10]}"
    async with AsyncSessionLocal() as db:
        user = User(
            username=username,
            name="日志测试用户",
            password_hash=hash_password("test-password"),
            role="admin",
            permissions=["*"],
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        token = create_access_token(user.id)

    # The request itself becomes a record. Credentials are discarded from saved headers.
    response = await client.get(
        "/api/system/users?scope=all&access_token=private",
        headers={"Authorization": f"Bearer {token}", "X-Api-Key": "private-key"},
    )
    assert response.status_code == 200

    listing = await client.get(
        "/api/system/logs?page=1&page_size=100", headers={"Authorization": f"Bearer {token}"}
    )
    assert listing.status_code == 200
    records = listing.json()["data"]["items"]
    record = next(item for item in records if item["url"].startswith("/api/system/users?scope=all"))
    assert record["username"] == username
    assert record["method"] == "GET"
    assert record["operationType"] == "查询"
    assert record["result"] == "成功"
    assert record["durationMs"] >= 0

    detail = await client.get(
        f"/api/system/logs/{record['id']}", headers={"Authorization": f"Bearer {token}"}
    )
    assert detail.status_code == 200
    detail_data = detail.json()["data"]["detail"]
    assert "authorization" not in {key.lower() for key in detail_data["request_headers"]}
    assert "x-api-key" not in {key.lower() for key in detail_data["request_headers"]}
    assert detail_data["query"]["access_token"] == "***"


@pytest.mark.asyncio
async def test_login_log_keeps_username_but_masks_password(client):
    username = f"login_audit_{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        db.add(User(
            username=username,
            name="登录日志用户",
            password_hash=hash_password("known-test-password"),
            role="operator",
            permissions=[],
            is_active=True,
        ))
        await db.commit()
    response = await client.post(
        "/api/auth/login", json={"username": username, "password": "known-test-password"}
    )
    assert response.status_code == 200

    token = response.json()["data"]["token"]
    listing = await client.get(
        "/api/system/logs?page=1&page_size=100",
        headers={"Authorization": f"Bearer {token}"},
    )
    record = next(
        item for item in listing.json()["data"]["items"]
        if item["url"] == "/api/auth/login"
    )
    assert record["username"] == username
    token = response.json()["data"]["token"]
    detail = await client.get(
        f"/api/system/logs/{record['id']}", headers={"Authorization": f"Bearer {token}"}
    )
    details = detail.json()["data"]["detail"]
    assert details["request_body"]["password"] == "***"
    assert details["response_body"]["data"]["token"] == "***"


@pytest.mark.asyncio
async def test_api_logs_default_page_size_is_ten(client):
    username = f"page_audit_{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        user = User(
            username=username,
            name="日志分页测试用户",
            password_hash=hash_password("test-password"),
            role="admin",
            permissions=["*"],
            is_active=True,
        )
        db.add(user)
        await db.flush()
        db.add_all([
            ApiLog(
                username=username,
                method="GET",
                url=f"/api/test/{index}",
                result="成功",
                status_code=200,
                detail={},
            )
            for index in range(11)
        ])
        await db.commit()
        token = create_access_token(user.id)

    response = await client.get(
        "/api/system/logs?page=1", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert len(payload["items"]) == 10
    assert payload["total"] >= 11
