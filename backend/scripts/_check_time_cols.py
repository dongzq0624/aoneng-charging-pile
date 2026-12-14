"""查各表的时间字段名。"""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    tables = ["chat_message", "rag_eval_result", "sys_api_log", "sys_dashboard_stat"]

    async with AsyncSessionLocal() as db:
        for t in tables:
            r = await db.execute(text(
                f"SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
                f"WHERE TABLE_NAME='{t}' AND TABLE_SCHEMA=DATABASE() "
                f"AND (COLUMN_NAME LIKE '%time%' OR COLUMN_NAME LIKE '%date%' OR COLUMN_NAME LIKE '%at%')"
            ))
            cols = r.fetchall()
            print(f"\n{t}:")
            for c in cols:
                print(f"  {c[0]} ({c[1]})")

asyncio.run(main())
