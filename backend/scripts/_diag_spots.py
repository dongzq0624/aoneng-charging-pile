import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, content, created_at FROM chat_message "
            "WHERE role='assistant' AND DATE(created_at) >= CURDATE() - INTERVAL 7 DAY "
            "AND (content LIKE '%variants%' OR content LIKE '%capacity%' OR content LIKE '%安装%') "
            "ORDER BY id DESC LIMIT 5"
        ))
        rows = r.fetchall()
        print(f"=== 可能含 capacity_report 的消息 {len(rows)} 条 ===\n")
        for msg_id, content, ts in rows:
            try:
                data = json.loads(content)
            except:
                print(f"msg_id={msg_id}: non-json ({len(content)} chars)")
                continue
            # 递归找 capacity_report 或 variants
            def find(obj, key):
                if isinstance(obj, dict):
                    if key in obj: return obj[key]
                    for v in obj.values():
                        r = find(v, key)
                        if r is not None: return r
                elif isinstance(obj, list):
                    for item in obj:
                        r = find(item, key)
                        if r is not None: return r
                return None
            
            variants = find(data, "variants")
            parking = find(data, "parking_spots")
            if variants and isinstance(variants, list):
                print(f"msg_id={msg_id} at={ts}")
                print(f"  parking_spots = {parking}")
                for v in variants[:3]:
                    qty = v.get("quantity", "?")
                    cov = v.get("spots_coverage", "?")
                    label = v.get("label", "?")
                    expected = round(qty / parking * 100, 1) if parking and qty != "?" else "?"
                    print(f"  {label}: qty={qty} spots_coverage={cov} expected={expected}  {'✅' if cov==expected else '❌'}")
                print()

asyncio.run(main())
