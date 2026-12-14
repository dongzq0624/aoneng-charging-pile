import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace, created_at FROM chat_message "
            "WHERE id >= 2035 AND role='assistant' "
            "ORDER BY id DESC"
        ))
        for msg_id, trace_str, ts in r.fetchall():
            print(f"msg_id={msg_id} ts={ts}")
            if not trace_str:
                print("  (无 trace)")
                continue
            try:
                trace = json.loads(trace_str) if isinstance(trace_str, str) else trace_str
            except Exception as e:
                print(f"  parse fail: {e}")
                continue
            for t in trace:
                if isinstance(t, dict):
                    node = t.get("node", "")
                    detail = t.get("detail", {})
                    keys = list(detail.keys()) if isinstance(detail, dict) else str(type(detail))
                    intent = detail.get("intent", "") if isinstance(detail, dict) else ""
                    conf = detail.get("confidence", "") if isinstance(detail, dict) else ""
                    print(f"  node={node}  keys={keys[:6]}{'...' if len(keys)>6 else ''}  intent={intent}  conf={conf}")
            print()

asyncio.run(main())
