from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_redis_client_has_bounded_timeouts_and_closes(monkeypatch):
    from app.core import redis as redis_module

    captured = {}

    class FakeClient:
        closed = False

        async def ping(self):
            return True

        async def aclose(self):
            self.closed = True

    fake_client = FakeClient()

    class FakeRedis:
        @staticmethod
        def from_url(url, **kwargs):
            captured["url"] = url
            captured.update(kwargs)
            return fake_client

    monkeypatch.setattr(redis_module, "Redis", FakeRedis)
    monkeypatch.setattr(redis_module, "_client", None)

    assert await redis_module.redis_available() is True
    assert captured["socket_connect_timeout"] == redis_module.REDIS_CONNECT_TIMEOUT_SECONDS
    assert captured["socket_timeout"] == redis_module.REDIS_SOCKET_TIMEOUT_SECONDS
    assert captured["health_check_interval"] > 0

    await redis_module.close_redis()

    assert fake_client.closed is True
    assert redis_module._client is None


@pytest.mark.asyncio
async def test_redis_availability_probe_fails_closed_without_blocking(monkeypatch):
    from app.core import redis as redis_module

    class FakeClient:
        async def ping(self):
            raise TimeoutError("redis unavailable")

    monkeypatch.setattr(redis_module, "Redis", object())
    monkeypatch.setattr(redis_module, "_client", FakeClient())

    assert await redis_module.redis_available() is False
