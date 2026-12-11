"""List all DB tables + count rows with today's date."""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # list all tables
        result = await db.execute(text("SHOW TABLES"))
        tables = [row[0] for row in result.fetchall()]
        print(f"[Tables] {len(tables)} total:")
        for t in sorted(tables):
            cnt = await db.execute(text(f"SELECT COUNT(*) FROM {t}"))
            n = cnt.scalar()
            print(f"  {t}: {n} rows")

asyncio.run(main())
