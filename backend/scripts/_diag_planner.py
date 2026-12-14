import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text("""
            SELECT id, agent_trace FROM chat_message 
            WHERE id >= 2030 AND role='assistant'
            ORDER BY id DESC
        """))
        for msg_id, trace_str in r.fetchall():
            if not trace_str: continue
            try: trace = json.loads(trace_str)
            except: continue
            
            print(f"=== msg_id={msg_id} ===")
            for t in trace:
                if not isinstance(t, dict): continue
                node = t.get("node","")
                if "planner" not in node: continue
                d = t.get("detail") or {}
                print(f"  node={node}")
                print(f"    duration_ms={d.get('duration_ms')}")
                print(f"    status={d.get('status')}")
                print(f"    keys={list(d.keys())}")

asyncio.run(main())
