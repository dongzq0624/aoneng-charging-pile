from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.core.sse import format_sse
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.user import User


async def _create_user() -> User:
    async with AsyncSessionLocal() as db:
        user = User(
            username=f"chat_test_{uuid.uuid4().hex}",
            name="会话测试用户",
            password_hash=hash_password("test-password"),
            role="operator",
            permissions=[],
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest.mark.asyncio
async def test_session_crud_and_owner_isolation(client):
    owner = await _create_user()
    stranger = await _create_user()
    headers = _headers(owner)

    created = await client.post("/api/chat/sessions", headers=headers, json={"title": "故障咨询"})
    assert created.status_code == 200
    session = created.json()["data"]
    session_id = session["id"]
    assert session["title"] == "故障咨询"

    listing = await client.get("/api/chat/sessions", headers=headers)
    assert [item["id"] for item in listing.json()["data"]] == [session_id]

    forbidden = await client.get(
        f"/api/chat/sessions/{session_id}/messages", headers=_headers(stranger)
    )
    assert forbidden.status_code == 404

    deleted = await client.delete(f"/api/chat/sessions/{session_id}", headers=headers)
    assert deleted.status_code == 200
    assert (await client.get("/api/chat/sessions", headers=headers)).json()["data"] == []


@pytest.mark.asyncio
async def test_stream_persists_user_and_agent_messages(client, monkeypatch):
    from app.agent import graph

    user = await _create_user()

    async def fake_agent(query, user_id=0, session_id=None, history=None, mode="knowledge_qa"):
        assert query == "E08 怎么处理？"
        assert session_id is not None
        assert history == []
        assert mode == "knowledge_qa"
        yield format_sse({"session_id": str(session_id)}, event="start")
        yield format_sse(
            {"node": "retrieve", "detail": {"chunks": 1}}, event="agent_trace"
        )
        yield format_sse({"delta": "请检查连接。"}, event="token")
        yield format_sse(
            {"citations": [{"doc": "故障码手册", "section": "E08", "page": 2}]},
            event="citations",
        )
        yield format_sse({"done": True, "trace": []}, event="done")

    monkeypatch.setattr(graph, "run_agent_stream", fake_agent)
    response = await client.post(
        "/api/chat/stream",
        headers=_headers(user),
        json={"content": "E08 怎么处理？", "stream": True},
    )
    assert response.status_code == 200
    assert "event: token" in response.text
    assert "assistant_message_id" in response.text

    async with AsyncSessionLocal() as db:
        sessions = (
            await db.scalars(select(ChatSession).where(ChatSession.user_id == user.id))
        ).all()
        assert len(sessions) == 1
        session = sessions[0]
        messages = (
            await db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == session.id)
                .order_by(ChatMessage.id)
            )
        ).all()
        assert [message.role for message in messages] == ["user", "assistant"]
        assert messages[0].content == "E08 怎么处理？"
        assert messages[1].content == "请检查连接。"
        assert messages[1].citations[0]["doc"] == "故障码手册"

    history = await client.get(
        f"/api/chat/sessions/{session.id}/messages", headers=_headers(user)
    )
    assert len(history.json()["data"]) == 2
