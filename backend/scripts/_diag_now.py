"""Full diagnose of current ingest status + backend logs."""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import select, text
    from app.models.db.knowledge import KnowledgeIngestJob, KnowledgeDoc

    async with AsyncSessionLocal() as db:
        # All jobs
        jobs = (await db.execute(select(KnowledgeIngestJob).order_by(KnowledgeIngestJob.id.desc()))).fetchall()
        print(f"[All jobs] count={len(jobs)}")
        for j in jobs[:5]:
            print(f"  job_id={j[0].id} doc_id={j[0].doc_id} status={j[0].status} attempts={j[0].attempts} locked_at={j[0].locked_at} err={str(j[0].error or '')[:120]}")

        # doc 15
        doc = await db.get(KnowledgeDoc, 15)
        print(f"\n[Doc 15] status={doc.status} chunks={doc.chunk_count} enabled={doc.enabled}")

        # chunk count for doc 15
        cnt = await db.execute(text("SELECT COUNT(*) FROM kb_chunk WHERE doc_id=15"))
        print(f"[kb_chunk doc_id=15] rows={cnt.scalar()}")

asyncio.run(main())
