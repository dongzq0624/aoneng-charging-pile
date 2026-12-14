"""Show real agent_trace to check for duplicate _agent vs _agent collisions."""
import asyncio, sys, json
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        rows = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message WHERE role='assistant' ORDER BY id DESC LIMIT 3"
        ))
        for r in rows.fetchall():
            print(f"\n=== msg_id={r[0]} ===")
            trace = r[1]
            if isinstance(trace, bytes):
                trace = trace.decode('utf-8')
            if not trace:
                print("  empty trace")
                continue
            trace = json.loads(trace)
            # Find all "status" + "duration_ms" entries
            print(f"  all nodes ({len(trace)} total):")
            for i, e in enumerate(trace):
                node = e.get("node", "?")
                d = e.get("detail") or {}
                dur = d.get("duration_ms", "-")
                status = d.get("status", "")
                is_top = "status" in d
                print(f"    [{i:2d}] {node:30s} dur={str(dur):>10s}  status={status:7s}  has_status_field={is_top}")

asyncio.run(main())
