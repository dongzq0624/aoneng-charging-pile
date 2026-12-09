"""知识库持久任务执行器。任务状态保存在 MySQL，进程重启后可恢复。"""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, or_, select, update

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.document import extract_document_segments
from app.core.logging import get_logger
from app.models.db.knowledge import KnowledgeCleanupJob, KnowledgeChunk, KnowledgeDoc, KnowledgeIngestJob
from app.rag.ingest import ingest_document, ingest_document_mineru  # noqa: F401  新入口

logger = get_logger(__name__)

def _stored_file_path(file_url: str) -> Path:
    return Path(settings.UPLOAD_DIR).resolve() / Path(file_url).name

async def _recover_stale_jobs() -> None:
    cutoff = datetime.now() - timedelta(minutes=settings.KNOWLEDGE_JOB_STALE_MINUTES)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(KnowledgeIngestJob)
            .where(
                KnowledgeIngestJob.status == "processing",
                or_(
                    KnowledgeIngestJob.locked_at.is_(None),
                    KnowledgeIngestJob.locked_at < cutoff,
                ),
            )
            .values(status="pending", locked_at=None, error="任务中断，等待自动恢复")
        )
        await db.execute(
            update(KnowledgeCleanupJob)
            .where(
                or_(
                    (
                        (KnowledgeCleanupJob.status == "processing")
                        & or_(
                            KnowledgeCleanupJob.locked_at.is_(None),
                            KnowledgeCleanupJob.locked_at < cutoff,
                        )
                    ),
                    (
                        (KnowledgeCleanupJob.status == "failed")
                        & (KnowledgeCleanupJob.updated_at < cutoff)
                    ),
                )
            )
            .values(status="pending", attempts=0, locked_at=None, error="清理任务等待自动重试")
        )
        await db.commit()

async def _sweep_orphan_uploads() -> None:
    """Remove abandoned upload temp/final files older than a grace window."""
    root = Path(settings.UPLOAD_DIR).resolve()
    if not root.is_dir():
        return
    async with AsyncSessionLocal() as db:
        referenced = set((await db.scalars(select(KnowledgeDoc.file_url))).all())
    cutoff = datetime.now().timestamp() - 24 * 60 * 60
    managed_name = re.compile(r"(?:\.upload-[a-f0-9]+\.tmp|\d+_.+)")
    for path in root.iterdir():
        try:
            if (
                path.is_file()
                and managed_name.fullmatch(path.name)
                and path.name not in referenced
                and path.stat().st_mtime < cutoff
            ):
                await asyncio.to_thread(path.unlink, missing_ok=True)
        except OSError as exc:
            logger.warning("清理孤立上传文件失败 path={} error={}", path.name, type(exc).__name__)

async def _heartbeat_job(model, job_id: int) -> None:
    interval = max(1.0, settings.KNOWLEDGE_JOB_HEARTBEAT_SECONDS)
    while True:
        await asyncio.sleep(interval)
        try:
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(model)
                    .where(model.id == job_id, model.status == "processing")
                    .values(locked_at=datetime.now())
                )
                await db.commit()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
 # A transient heartbeat DB failure must not mask the job's real result;
 # stale-job recovery remains the safety net if the lease cannot renew.
            logger.warning(
                "知识库任务心跳更新失败 job_id={} error_type={}", job_id, type(exc).__name__
            )

async def _claim_next_cleanup_job() -> int | None:
    async with AsyncSessionLocal() as db:
        async with db.begin():
            stmt = (
                select(KnowledgeCleanupJob)
                .where(KnowledgeCleanupJob.status == "pending")
                .order_by(KnowledgeCleanupJob.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            job = await db.scalar(stmt)
            if not job:
                return None
            job.status = "processing"
            job.attempts += 1
            job.error = None
            job.locked_at = datetime.now()
            return job.id

async def _process_cleanup_job(job_id: int) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(KnowledgeCleanupJob, job_id)
        if not job:
            return
        doc_id, file_url, delete_file = job.doc_id, job.file_url, job.delete_file

    heartbeat = asyncio.create_task(_heartbeat_job(KnowledgeCleanupJob, job_id))
    try:
        from app.core.milvus import delete_by_doc as milvus_delete_by_doc

        await asyncio.to_thread(milvus_delete_by_doc, doc_id)
        if delete_file and file_url:
            file_path = _stored_file_path(file_url)
            await asyncio.to_thread(file_path.unlink, missing_ok=True)
        async with AsyncSessionLocal() as db:
            async with db.begin():
                cleanup = await db.get(KnowledgeCleanupJob, job_id)
                if cleanup:
                    await db.delete(cleanup)
        logger.info("知识库清理完成 cleanup_job_id={} doc_id={}", job_id, doc_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("知识库清理失败 cleanup_job_id={} doc_id={}: {}", job_id, doc_id, exc)
        async with AsyncSessionLocal() as db:
            async with db.begin():
                cleanup = await db.get(KnowledgeCleanupJob, job_id)
                if cleanup:
                    cleanup.status = (
                        "failed"
                        if cleanup.attempts >= settings.KNOWLEDGE_CLEANUP_MAX_ATTEMPTS
                        else "pending"
                    )
                    cleanup.error = str(exc).strip()[:4000] or exc.__class__.__name__
                    cleanup.locked_at = None
    finally:
        heartbeat.cancel()
        try:
            await heartbeat
        except asyncio.CancelledError:
            pass

async def _claim_next_job() -> int | None:
    """使用行锁领取一个任务；MySQL 多 worker 下不会重复领取。"""
    async with AsyncSessionLocal() as db:
        async with db.begin():
            stmt = (
                select(KnowledgeIngestJob)
                .where(KnowledgeIngestJob.status == "pending")
                .order_by(KnowledgeIngestJob.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            job = await db.scalar(stmt)
            if not job:
                return None
            job.status = "processing"
            job.attempts += 1
            job.error = None
            job.locked_at = datetime.now()
            doc = await db.get(KnowledgeDoc, job.doc_id)
            if doc:
                doc.status = "processing"
                doc.chunk_count = 0
            return job.id

async def _finish_job(job_id: int, result: dict) -> None:
    async with AsyncSessionLocal() as db:
        async with db.begin():
            job = await db.get(KnowledgeIngestJob, job_id)
            if not job:
                return
            doc = await db.get(KnowledgeDoc, job.doc_id)
            if not doc:
                await db.delete(job)
                return
            job.status = "completed"
            job.error = None
            job.locked_at = None
            doc.chunk_count = result["parent_chunks"]
            doc.status = "ready"

async def _fail_job(job_id: int, exc: Exception) -> None:
    error = str(exc).strip() or exc.__class__.__name__
    async with AsyncSessionLocal() as db:
        async with db.begin():
            job = await db.get(KnowledgeIngestJob, job_id)
            if not job:
                return
            exhausted = job.attempts >= settings.KNOWLEDGE_JOB_MAX_ATTEMPTS
            job.status = "failed" if exhausted else "pending"
            job.error = error[:4000]
            job.locked_at = None
            doc = await db.get(KnowledgeDoc, job.doc_id)
            if doc:
                doc.status = "failed" if exhausted else "pending"
                doc.chunk_count = 0
                if exhausted:
                    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == doc.id))
            if exhausted:
                db.add(KnowledgeCleanupJob(doc_id=job.doc_id, delete_file=False))

async def process_knowledge_job(job_id: int) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(KnowledgeIngestJob, job_id)
        if not job:
            return
        doc = await db.get(KnowledgeDoc, job.doc_id)
        if not doc or not doc.file_url:
            await _fail_job(job_id, RuntimeError("文档或原始文件记录不存在"))
            return
        doc_id = doc.id
        file_type = doc.file_type
        file_path = _stored_file_path(doc.file_url)

    heartbeat = asyncio.create_task(_heartbeat_job(KnowledgeIngestJob, job_id))
    try:
        if not file_path.is_file():
            raise FileNotFoundError("原始文件不存在")

 # ---- 当前版本: PDF 优先走 MinerU 深度解析，带降级 ----
        use_mineru = (
            settings.MINERU_ENABLED
            and file_type.lower() == "pdf"
            and getattr(settings, "MINERU_TOKEN", "")
        )

        if use_mineru:
            try:
                logger.info("知识库任务走 MinerU 路径 job_id={} doc_id={}", job_id, doc_id)
                result = await ingest_document_mineru(doc_id, str(file_path))
            except Exception as mineru_err:  # noqa: BLE001
                logger.warning(
                    "MinerU 路径失败，降级原生解析 job_id={} error={}",
                    job_id, mineru_err,
                )
                segments = await asyncio.to_thread(
                    extract_document_segments, str(file_path), file_type,
                )
                if not any(str(segment.get("text") or "").strip() for segment in segments):
                    raise ValueError("文件无法解析出有效文本内容")
                result = await ingest_document(doc_id, segments)
        else:
            segments = await asyncio.to_thread(extract_document_segments, str(file_path), file_type)
            if not any(str(segment.get("text") or "").strip() for segment in segments):
                raise ValueError("文件无法解析出有效文本内容")
            result = await ingest_document(doc_id, segments)

        await _finish_job(job_id, result)
        logger.info("知识库任务完成 job_id={} doc_id={}", job_id, doc_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("知识库任务失败 job_id={} doc_id={}: {}", job_id, doc_id, exc)
        await _fail_job(job_id, exc)
    finally:
        heartbeat.cancel()
        try:
            await heartbeat
        except asyncio.CancelledError:
            pass

async def run_knowledge_worker(stop_event: asyncio.Event) -> None:
    """轮询持久任务，空闲时等待；停止事件用于应用优雅关闭。"""
    await _recover_stale_jobs()
    await _sweep_orphan_uploads()
    while not stop_event.is_set():
        try:
            cleanup_job_id = await _claim_next_cleanup_job()
            if cleanup_job_id is not None:
                await _process_cleanup_job(cleanup_job_id)
            else:
                job_id = await _claim_next_job()
                if job_id is not None:
                    await process_knowledge_job(job_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("知识库 worker 轮询异常: {}", exc)
        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=settings.KNOWLEDGE_JOB_POLL_SECONDS,
            )
        except TimeoutError:
            await _recover_stale_jobs()
