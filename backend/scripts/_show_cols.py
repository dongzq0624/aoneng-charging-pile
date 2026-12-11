"""Show columns of RAG-relevant tables."""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    tables = ["chat_message", "chat_session", "rag_eval_result", "sys_api_log", "sys_dashboard_stat"]
    async with AsyncSessionLocal() as db:
        for t in tables:
            cols = await db.execute(text(f"DESCRIBE {t}"))
            print(f"\n[{t}]")
            for c in cols.fetchall():
                print(f"  {c[0]:30s} {c[1]:20s} {c[2]:5s} {c[3]:5s}")

asyncio.run(main())
