from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.db.knowledge import KnowledgeCleanupJob, KnowledgeDoc, KnowledgeIngestJob
from app.models.db.user import User
from app.tasks import knowledge as knowledge_tasks


async def _create_user(role: str, permissions: list[str]) -> int:
    async with AsyncSessionLocal() as db:
        user = User(
            username=f"test_{role}_{id(permissions)}",
            name="测试用户",
            password_hash=hash_password("test-password"),
            role=role,
            permissions=permissions,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        return user.id


def _auth(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.mark.asyncio
async def test_upload_rejects_content_over_configured_limit(client, monkeypatch):
    from app.core.config import settings

    # Exercise the API limit with a small payload; the production default is
    # asserted separately so the test does not transfer a 100MB multipart body.
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
    user_id = await _create_user("operator", ["knowledge:*"])
    response = await client.post(
        "/api/knowledge/docs/upload",
        headers=_auth(user_id),
        files={"file": ("oversize.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
        data={"category": "未分类"},
    )
    assert response.status_code == 413
    assert "1 MB" in response.json()["message"]


def test_default_upload_limit_is_100mb_without_loading_dotenv():
    from app.core.config import Settings

    assert Settings.model_fields["MAX_UPLOAD_SIZE_MB"].default == 100


@pytest.mark.asyncio
async def test_upload_rejects_fake_pdf_extension(client):
    user_id = await _create_user("operator", ["knowledge:*"])
    response = await client.post(
        "/api/knowledge/docs/upload",
        headers=_auth(user_id),
        files={"file": ("fake.pdf", b"plain text, not a pdf", "application/pdf")},
        data={"category": "未分类"},
    )
    assert response.status_code == 200
    assert response.json()["code"] != 0
    assert "PDF" in response.json()["message"]


@pytest.mark.asyncio
async def test_upload_rejects_files_without_text_extraction_support(client):
    user_id = await _create_user("operator", ["knowledge:*"])
    response = await client.post(
        "/api/knowledge/docs/upload",
        headers=_auth(user_id),
        files={"file": ("photo.png", b"not-indexable", "image/png")},
        data={"category": "未分类"},
    )
    assert response.status_code == 200
    assert response.json()["code"] != 0
    assert "DOCX" in response.json()["message"]


def test_document_extraction_stops_at_configured_text_limit(tmp_path):
    from app.core.document import extract_document_segments

    path = tmp_path / "large.txt"
    path.write_text("x" * 20, encoding="utf-8")
    with pytest.raises(ValueError, match="超过限制"):
        extract_document_segments(str(path), "txt", max_chars=10)


@pytest.mark.asyncio
async def test_agent_cannot_read_knowledge_management(client):
    user_id = await _create_user("agent", ["ticket:*"])
    response = await client.get("/api/knowledge/docs", headers=_auth(user_id))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_failed_document_can_be_manually_rechunked(client):
    user_id = await _create_user("operator", ["knowledge:*"])
    async with AsyncSessionLocal() as db:
        doc = KnowledgeDoc(
            name="retry-chunk.txt",
            category="未分类",
            file_type="txt",
            file_url="retry-chunk.txt",
            status="failed",
            chunk_count=0,
        )
        db.add(doc)
        await db.flush()
        job = KnowledgeIngestJob(
            doc_id=doc.id,
            content_hash="1" * 64,
            status="failed",
            attempts=5,
            error="测试失败",
        )
        db.add(job)
        await db.commit()
        doc_id = doc.id
        job_id = job.id

    response = await client.post(
        f"/api/knowledge/docs/{doc_id}/chunk",
        headers=_auth(user_id),
        json={},
    )

    assert response.status_code == 200
    assert response.json()["code"] == 0
    async with AsyncSessionLocal() as db:
        doc = await db.get(KnowledgeDoc, doc_id)
        job = await db.get(KnowledgeIngestJob, job_id)
        assert doc.status == "pending"
        assert doc.chunk_count == 0
        assert job.status == "pending"
        assert job.attempts == 0


@pytest.mark.asyncio
async def test_worker_retries_then_marks_ready(monkeypatch, tmp_path):
    monkeypatch.setattr(knowledge_tasks.settings, "UPLOAD_DIR", str(tmp_path))
    async with AsyncSessionLocal() as db:
        user = User(
            username="worker_test",
            name="测试用户",
            password_hash=hash_password("test-password"),
            role="operator",
            permissions=["knowledge:*"] ,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        doc = KnowledgeDoc(
            name="sample.txt",
            category="未分类",
            file_type="txt",
            file_url="test-worker.txt",
            status="pending",
            chunk_count=0,
        )
        db.add(doc)
        await db.flush()
        job = KnowledgeIngestJob(
            doc_id=doc.id,
            content_hash="0" * 64,
            status="processing",
            attempts=1,
        )
        db.add(job)
        await db.commit()
        job_id = job.id
        doc_id = doc.id

    (tmp_path / "test-worker.txt").write_text("有效文档内容", encoding="utf-8")

    async def fail_once(doc_id: int, text: str):
        raise RuntimeError("Milvus unavailable")

    monkeypatch.setattr(knowledge_tasks, "ingest_document", fail_once)
    await knowledge_tasks.process_knowledge_job(job_id)
    async with AsyncSessionLocal() as db:
        job = await db.get(KnowledgeIngestJob, job_id)
        doc = await db.get(KnowledgeDoc, doc_id)
        assert job.status == "pending"
        assert doc.status == "pending"

    async def success(doc_id: int, text: str):
        return {"parent_chunks": 1, "child_chunks": 1, "child_vectors_written": 1}

    monkeypatch.setattr(knowledge_tasks, "ingest_document", success)
    await knowledge_tasks.process_knowledge_job(job_id)
    async with AsyncSessionLocal() as db:
        job = await db.get(KnowledgeIngestJob, job_id)
        doc = await db.get(KnowledgeDoc, doc_id)
        assert job.status == "completed"
        assert doc.status == "ready"
        assert doc.chunk_count == 1


@pytest.mark.asyncio
async def test_delete_document_commits_durable_cleanup_intent(client, monkeypatch, tmp_path):
    from app.core.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    user_id = await _create_user("operator", ["knowledge:*"])
    file_name = "delete-test.txt"
    (tmp_path / file_name).write_text("document", encoding="utf-8")
    async with AsyncSessionLocal() as db:
        doc = KnowledgeDoc(
            name=file_name,
            category="未分类",
            file_type="txt",
            file_url=file_name,
            status="ready",
        )
        db.add(doc)
        await db.commit()
        doc_id = doc.id

    response = await client.delete(
        f"/api/knowledge/docs/{doc_id}", headers=_auth(user_id)
    )

    assert response.status_code == 200
    assert (tmp_path / file_name).exists()
    async with AsyncSessionLocal() as db:
        assert await db.get(KnowledgeDoc, doc_id) is None
        cleanup = await db.scalar(
            select(KnowledgeCleanupJob).where(KnowledgeCleanupJob.doc_id == doc_id)
        )
        assert cleanup is not None
        assert cleanup.delete_file is True
