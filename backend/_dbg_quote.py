import asyncio, json
from sqlalchemy import text
from app.core.database import AsyncSessionLocal

async def main():
    async with AsyncSessionLocal() as s:
        rows = await s.execute(text(
            "SELECT id, quote_no, customer_name, status, total_amount, config, amount_detail "
            "FROM biz_quote ORDER BY id DESC LIMIT 5"
        ))
        for r in rows.fetchall():
            qid, no, cust, st, amt, cfg, adet = r
            print(f"\n=== #{qid} {no} ({cust}) status={st} amt={amt}分 ===")
            print(f"  config (type={type(cfg).__name__}): {json.dumps(cfg, ensure_ascii=False)[:400]}")
            print(f"  amount_detail: {json.dumps(adet, ensure_ascii=False)[:400]}")

asyncio.run(main())
