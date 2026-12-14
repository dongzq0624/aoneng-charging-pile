import asyncio, sys
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text
    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_NAME='sys_api_log' AND TABLE_SCHEMA=DATABASE() ORDER BY ORDINAL_POSITION"
        ))
        print([row[0] for row in r.fetchall()])
asyncio.run(main())
