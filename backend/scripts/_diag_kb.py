"""Diagnose stuck ingest for 充电桩各型号安装规范问答手册.docx."""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import select
    from app.models.db.knowledge import KnowledgeIngestJob, KnowledgeDoc

    async with AsyncSessionLocal() as db:
        # all docs
        docs = (await db.execute(select(KnowledgeDoc).order_by(KnowledgeDoc.id.desc()))).fetchall()
        print(f"[All docs] count={len(docs)}")
        for d in docs:
            print(f"  doc_id={d[0].id} name={d[0].name[:45]} status={d[0].status} chunks={d[0].chunk_count} type={d[0].file_type}")

        # all jobs
        jobs = (await db.execute(select(KnowledgeIngestJob).order_by(KnowledgeIngestJob.id.desc()))).fetchall()
        print(f"\n[All ingest jobs] count={len(jobs)}")
        for j in jobs[:8]:
            print(f"  job_id={j[0].id} doc_id={j[0].doc_id} status={j[0].status} attempts={j[0].attempts} err={str(j[0].error or '')[:100]} locked_at={j[0].locked_at}")

asyncio.run(main())
