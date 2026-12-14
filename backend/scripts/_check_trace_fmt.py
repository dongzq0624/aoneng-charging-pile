import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message WHERE agent_trace IS NOT NULL ORDER BY id DESC LIMIT 1"
        ))
        row = r.fetchone()
        if row:
            trace = json.loads(row[1])
            print(f"msg_id={row[0]} trace type={type(trace)} len={len(trace)}\n")
            for i, node in enumerate(trace):
                if isinstance(node, dict):
                    print(f"[{i}] dict keys={list(node.keys())}  node={node.get('node','?')}  type={type(node.get('node'))}")
                else:
                    print(f"[{i}] {type(node).__name__}  val={node!r}")

asyncio.run(main())
