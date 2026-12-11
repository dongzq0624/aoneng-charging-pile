"""Reset stuck jobs + doc status."""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text
    from app.models.db.knowledge import KnowledgeIngestJob, KnowledgeDoc

    async with AsyncSessionLocal() as db:
        await db.execute(text("UPDATE kb_ingest_job SET status='pending', locked_at=NULL, attempts=0 WHERE status='processing'"))
        await db.execute(text("UPDATE kb_doc SET status='pending', chunk_count=0 WHERE status='processing'"))
        await db.commit()
        print("Reset done.")
        from sqlalchemy import select
        docs = (await db.execute(select(KnowledgeDoc).order_by(KnowledgeDoc.id.desc()))).fetchall()
        for d in docs:
            print(f"  doc_id={d[0].id} status={d[0].status} chunks={d[0].chunk_count}")

asyncio.run(main())
