"""安全加固回归测试（N1 限流 / N2 探针 / R1 凭据治理 / N3 安全头 / N4 越权防护）。"""
from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.core.config import DEV_DEFAULT_JWT_SECRET, settings
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.db.user import User


# --------------------------------------------------------------------------- #
# 夹具：创建指定角色用户并返回 token
# --------------------------------------------------------------------------- #
async def _make_user(role: str) -> tuple[str, str]:
    username = f"sec_{role}_{uuid.uuid4().hex[:10]}"
    async with AsyncSessionLocal() as db:
        user = User(
            username=username,
            name=f"{role}测试用户",
            password_hash=hash_password("test-password"),
            role=role,
            permissions=["*"] if role == "admin" else [],
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return username, create_access_token(user.id)


# --------------------------------------------------------------------------- #
# R1：生产环境 JWT 安全断言
# --------------------------------------------------------------------------- #
class TestProdSafetyChecks:
    def test_prod_rejects_default_secret(self):
        from app.core.config import Settings

        with pytest.raises(ValidationError):
            Settings(APP_ENV="prod", JWT_SECRET_KEY=DEV_DEFAULT_JWT_SECRET)

    def test_prod_rejects_short_secret(self):
        from app.core.config import Settings

        with pytest.raises(ValidationError):
            Settings(APP_ENV="prod", JWT_SECRET_KEY="short-secret")

    def test_prod_rejects_debug_mode(self):
        from app.core.config import Settings

        with pytest.raises(ValidationError):
            Settings(APP_ENV="prod", DEBUG=True, JWT_SECRET_KEY="x" * 40)

    def test_prod_accepts_strong_secret(self):
        from app.core.config import Settings

        prod_settings = Settings(APP_ENV="prod", JWT_SECRET_KEY="a" * 40)
        assert prod_settings.APP_ENV == "prod"

    def test_dev_keeps_default_secret_allowed(self):
        # 开发环境仍允许默认密钥，保证本地开箱即用
        assert settings.APP_ENV.lower() != "prod"
        assert settings.JWT_SECRET_KEY  # conftest 注入的 test-secret


# --------------------------------------------------------------------------- #
# R1：首登改密标记 + 修改密码接口
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_login_returns_must_change_password_flag(client):
    username = f"pwd_{uuid.uuid4().hex[:10]}"
    async with AsyncSessionLocal() as db:
        db.add(User(
            username=username,
            name="改密测试",
            password_hash=hash_password("old-pass-123"),
            role="agent",
            permissions=[],
            is_active=True,
            must_change_password=True,
        ))
        await db.commit()

    resp = await client.post(
        "/api/auth/login", json={"username": username, "password": "old-pass-123"}
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["user"]["must_change_password"] is True
    token = resp.json()["data"]["token"]

    # 旧密码错误 → 401
    bad = await client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={"old_password": "wrong-old", "new_password": "brand-new-pwd-1"},
    )
    assert bad.status_code == 401

    # 新旧相同 → 业务错误
    same = await client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={"old_password": "old-pass-123", "new_password": "old-pass-123"},
    )
    assert same.status_code == 400

    # 正常改密 → 标记清零，新密码可登录、旧密码失效
    ok = await client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={"old_password": "old-pass-123", "new_password": "brand-new-pwd-1"},
    )
    assert ok.status_code == 200

    new_login = await client.post(
        "/api/auth/login", json={"username": username, "password": "brand-new-pwd-1"}
    )
    assert new_login.status_code == 200
    assert new_login.json()["data"]["user"]["must_change_password"] is False

    old_login = await client.post(
        "/api/auth/login", json={"username": username, "password": "old-pass-123"}
    )
    assert old_login.status_code == 401


@pytest.mark.asyncio
async def test_change_password_requires_login(client):
    resp = await client.post(
        "/api/auth/change-password",
        json={"old_password": "x", "new_password": "new-password-1"},
    )
    assert resp.status_code == 401


# --------------------------------------------------------------------------- #
# N1：限流中间件（仅作用于 /chat/stream，中间件先于路由鉴权执行）
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_chat_stream_rate_limit_returns_429(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
    session_id = f"rl-{uuid.uuid4().hex[:8]}"
    url = f"/api/chat/stream?session_id={session_id}"

    statuses = []
    for _ in range(5):
        resp = await client.post(url, json={"query": "测试限流"})
        statuses.append(resp.status_code)

    # 前 3 次放行（随后由路由层返回 401/422），第 4 次起被限流
    assert statuses[:3] != [429, 429, 429]
    assert statuses[3] == 429
    assert statuses[4] == 429
    assert "请求过于频繁" in resp.json()["message"]


@pytest.mark.asyncio
async def test_non_chat_paths_not_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 2)
    # /health 不在限流路径内，连续访问不应出现 429
    for _ in range(6):
        resp = await client.get("/health")
        assert resp.status_code == 200


# --------------------------------------------------------------------------- #
# N2：liveness / readiness 探针
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_livez_probe(client):
    resp = await client.get("/livez")
    assert resp.status_code == 200
    assert resp.json()["status"] == "alive"


@pytest.mark.asyncio
async def test_readyz_probe_reports_mysql_ok(client):
    resp = await client.get("/readyz")
    # MySQL（测试用 SQLite）为硬依赖且可用 → 不会 503；其余依赖缺失时允许 degraded
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["checks"]["mysql"]["ok"] is True


@pytest.mark.asyncio
async def test_legacy_health_endpoint_kept(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "ok"


# --------------------------------------------------------------------------- #
# N3：安全响应头
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_security_headers_present(client):
    resp = await client.get("/health")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "permissions-policy" in resp.headers


@pytest.mark.asyncio
async def test_csp_only_on_api_paths(client):
    api_resp = await client.get("/api/auth/me")  # 401 但仍经过中间件
    assert "default-src 'none'" in api_resp.headers.get("content-security-policy", "")

    doc_resp = await client.get("/health")
    assert "content-security-policy" not in doc_resp.headers


@pytest.mark.asyncio
async def test_hsts_absent_in_dev(client):
    # 测试环境 APP_ENV=dev，不应下发 HSTS
    resp = await client.get("/health")
    assert "strict-transport-security" not in resp.headers


# --------------------------------------------------------------------------- #
# N4：越权防护
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_rag_eval_history_requires_login(client):
    resp = await client.get("/api/rag-eval/history")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_rag_observability_config_status_requires_login(client):
    resp = await client.get("/api/rag-observability/config-status")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_agent_cannot_modify_global_config(client):
    _username, agent_token = await _make_user("agent")
    headers = {"Authorization": f"Bearer {agent_token}"}

    resp = await client.post("/api/system/config", headers=headers, json={"temperature": 0.2})
    assert resp.status_code == 403

    # 普通坐席也不能读取全量审计日志与用户列表
    assert (await client.get("/api/system/logs", headers=headers)).status_code == 403
    assert (await client.get("/api/system/users", headers=headers)).status_code == 403
    # 不能触发评测任务
    assert (await client.post("/api/rag-eval/run", headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_operator_can_read_logs_but_not_modify_config(client):
    _username, operator_token = await _make_user("operator")
    headers = {"Authorization": f"Bearer {operator_token}"}

    logs = await client.get("/api/system/logs", headers=headers)
    assert logs.status_code == 200

    forbidden = await client.post(
        "/api/system/config", headers=headers, json={"temperature": 0.1}
    )
    assert forbidden.status_code == 403


@pytest.mark.asyncio
async def test_admin_retains_full_access(client):
    _username, admin_token = await _make_user("admin")
    headers = {"Authorization": f"Bearer {admin_token}"}

    assert (await client.get("/api/system/users", headers=headers)).status_code == 200
    assert (await client.get("/api/system/config", headers=headers)).status_code == 200
    assert (
        await client.get("/api/rag-observability/config-status", headers=headers)
    ).status_code == 200
