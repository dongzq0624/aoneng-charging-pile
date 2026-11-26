from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.db.knowledge import (
    KnowledgeChunk,
    KnowledgeCleanupJob,
    KnowledgeDoc,
)
from app.tasks import knowledge as knowledge_tasks


@pytest.mark.asyncio
async def test_bm25_only_returns_ready_enabled_documents(client):
    marker = f"bm25marker{uuid.uuid4().hex}"
    async with AsyncSessionLocal() as db:
        ready = KnowledgeDoc(
            name="ready marker document",
            category="测试",
            file_type="txt",
            status="ready",
            enabled=True,
        )
        processing = KnowledgeDoc(
            name="processing marker document",
            category="测试",
            file_type="txt",
            status="processing",
            enabled=True,
        )
        disabled = KnowledgeDoc(
            name="disabled marker document",
            category="测试",
            file_type="txt",
            status="ready",
            enabled=False,
        )
        db.add_all([ready, processing, disabled])
        await db.flush()
        db.add_all(
            [
                KnowledgeChunk(
                    doc_id=doc.id,
                    parent_id=f"{doc.id}-p0",
                    content=f"{marker} employee schedule",
                    section="policy",
                )
                for doc in (ready, processing, disabled)
            ]
        )
        await db.commit()
        ready_id = ready.id

    from app.rag.retrievers.bm25 import bm25_search

    results = await bm25_search(marker)

    assert results
    assert {row["doc_id"] for row in results} == {ready_id}


@pytest.mark.asyncio
async def test_vector_retrieval_uses_mysql_parent_metadata_and_filters_documents(
    client, monkeypatch
):
    marker = uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        ready = KnowledgeDoc(
            name=f"vector-ready-{marker}",
            category="测试",
            file_type="txt",
            status="ready",
            enabled=True,
        )
        pending = KnowledgeDoc(
            name=f"vector-pending-{marker}",
            category="测试",
            file_type="txt",
            status="pending",
            enabled=True,
        )
        db.add_all([ready, pending])
        await db.flush()
        ready_parent = f"{ready.id}-p0"
        pending_parent = f"{pending.id}-p0"
        db.add_all(
            [
                KnowledgeChunk(
                    doc_id=ready.id,
                    parent_id=ready_parent,
                    content="canonical parent content",
                    section="PDF chapter 4",
                    page=9,
                ),
                KnowledgeChunk(
                    doc_id=pending.id,
                    parent_id=pending_parent,
                    content="must not be exposed",
                    section="pending chapter",
                    page=1,
                ),
            ]
        )
        await db.commit()
        ready_id, pending_id = ready.id, pending.id

    from app.core import milvus
    from app.llm import embedding
    from app.rag.retrievers import vector

    async def fake_embed(texts):
        return [[0.1, 0.2] for _ in texts]

    def fake_search(_vector, top_k=20):
        return [
            {"parent_id": ready_parent, "doc_id": ready_id, "score": 0.9},
            {"parent_id": pending_parent, "doc_id": pending_id, "score": 0.99},
        ][:top_k]

    monkeypatch.setattr(embedding, "embed", fake_embed)
    monkeypatch.setattr(milvus, "search_children", fake_search)

    results = await vector.vector_search("question")

    assert len(results) == 1
    assert results[0]["doc_id"] == ready_id
    assert results[0]["content"] == "canonical parent content"
    assert results[0]["section"] == "PDF chapter 4"
    assert results[0]["page"] == 9


@pytest.mark.asyncio
async def test_reindex_failure_preserves_existing_mysql_parent(client, monkeypatch):
    from app.rag import ingest

    async with AsyncSessionLocal() as db:
        doc = KnowledgeDoc(
            name=f"reindex-{uuid.uuid4().hex}.txt",
            category="测试",
            file_type="txt",
            status="ready",
            enabled=True,
        )
        db.add(doc)
        await db.flush()
        old_parent_id = f"{doc.id}-old-p0"
        db.add(
            KnowledgeChunk(
                doc_id=doc.id,
                parent_id=old_parent_id,
                content="old searchable content",
                section="old",
            )
        )
        await db.commit()
        doc_id = doc.id

    cleaned = []
    monkeypatch.setattr(ingest, "delete_by_parent_ids", lambda ids: cleaned.append(ids))

    async def fail_embedding(_texts):
        raise RuntimeError("embedding unavailable")

    monkeypatch.setattr(ingest, "embed", fail_embedding)
    with pytest.raises(RuntimeError, match="embedding unavailable"):
        await ingest.ingest_document(doc_id, "new content")

    async with AsyncSessionLocal() as db:
        chunks = (
            await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id))
        ).all()
    assert [(chunk.parent_id, chunk.content) for chunk in chunks] == [
        (old_parent_id, "old searchable content")
    ]
    assert cleaned and cleaned[0] != [old_parent_id]


@pytest.mark.asyncio
async def test_ingestion_batches_embeddings_and_preserves_segment_metadata(
    client, monkeypatch
):
    from app.rag import ingest

    async with AsyncSessionLocal() as db:
        doc = KnowledgeDoc(
            name=f"ingest-{uuid.uuid4().hex}.txt",
            category="测试",
            file_type="txt",
            status="processing",
            enabled=True,
        )
        db.add(doc)
        await db.commit()
        doc_id = doc.id
        db.add(
            KnowledgeChunk(
                doc_id=doc_id,
                parent_id=f"{doc_id}-old-p0",
                content="old parent must remain available until replacement commits",
                section="old",
            )
        )
        await db.commit()

    monkeypatch.setattr(ingest.settings, "EMBEDDING_BATCH_SIZE", 2)
    monkeypatch.setattr(ingest.settings, "MILVUS_INSERT_BATCH_SIZE", 2)
    deleted_parent_sets = []
    batches = []

    def fake_delete(parent_ids):
        deleted_parent_sets.append(parent_ids)

    async def fake_embed(texts):
        batches.append(len(texts))
        return [[0.1, 0.2] for _ in texts]

    persisted_batches = []

    def record_insert(rows, flush=True):
        persisted_batches.append((len(rows), flush))
        return len(rows)

    monkeypatch.setattr(ingest, "delete_by_parent_ids", fake_delete)
    monkeypatch.setattr(ingest, "embed", fake_embed)
    monkeypatch.setattr(ingest, "insert_children", record_insert)

    result = await ingest.ingest_document(
        doc_id,
        [
            {"text": "员工上班时间安排。" * 110, "page": 2, "section": "考勤制度"},
            {"text": "停车费用按园区公示执行。" * 110, "page": 7, "section": "停车管理"},
        ],
    )

    async with AsyncSessionLocal() as db:
        chunks = (
            await db.scalars(
                select(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc_id)
            )
        ).all()

    assert result["child_vectors_written"] == result["child_chunks"]
    assert len(deleted_parent_sets) == 1
    assert deleted_parent_sets[0] == [f"{doc_id}-old-p0"]
    assert len(batches) > 1
    assert max(batches) <= 2
    assert persisted_batches[-1][1] is True
    assert {chunk.page for chunk in chunks} == {2, 7}
    assert {chunk.section for chunk in chunks} == {"考勤制度", "停车管理"}


@pytest.mark.asyncio
async def test_cleanup_job_is_retried_when_milvus_delete_fails(client, monkeypatch):
    async with AsyncSessionLocal() as db:
        job = KnowledgeCleanupJob(
            doc_id=987654321,
            delete_file=False,
            status="processing",
            attempts=1,
        )
        db.add(job)
        await db.commit()
        job_id = job.id

    from app.core import milvus

    def fail_delete(_doc_id):
        raise RuntimeError("milvus unavailable")

    monkeypatch.setattr(milvus, "delete_by_doc", fail_delete)
    await knowledge_tasks._process_cleanup_job(job_id)

    async with AsyncSessionLocal() as db:
        job = await db.get(KnowledgeCleanupJob, job_id)
        assert job is not None
        assert job.status == "pending"
        assert job.attempts == 1
        assert "milvus unavailable" in job.error


@pytest.mark.asyncio
async def test_query_rewrite_expands_domain_aliases_without_changing_original():
    from app.rag.query_rewrite import rewrite

    queries = await rewrite("新员工上班时间是什么")

    assert queries[0] == "新员工上班时间是什么"
    assert "新员工工作时间是什么" in queries
    assert len(queries) <= 3
