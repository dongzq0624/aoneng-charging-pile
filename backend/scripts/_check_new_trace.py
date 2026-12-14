"""Show LATEST agent_trace after backend restart to check for duplicate nodes."""
import asyncio, sys, json
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        rows = await db.execute(text(
            "SELECT id, created_at, agent_trace FROM chat_message WHERE role='assistant' ORDER BY id DESC LIMIT 5"
        ))
        for r in rows.fetchall():
            trace = r[2]
            if isinstance(trace, bytes):
                trace = trace.decode('utf-8')
            print(f"\n=== msg_id={r[0]}  created={r[1]} ===")
            if not trace:
                print("  empty trace")
                continue
            trace = json.loads(trace)
            top_nodes = []
            sub_nodes = []
            for i, e in enumerate(trace):
                node = e.get("node", "?")
                d = e.get("detail") or {}
                dur = d.get("duration_ms", "-")
                is_top = isinstance(node, str) and node.endswith("_agent") and "status" in d
                print(f"  [{i:2d}] node={node:30s} dur={str(dur):>10s}  is_top_level={is_top}  has_status={'status' in d}")
                if is_top:
                    top_nodes.append((node, float(dur) if isinstance(dur, (int, float)) else 0))
                else:
                    sub_nodes.append((node, float(dur) if isinstance(dur, (int, float)) else 0))
            # 汇总
            top_total = sum(d for _, d in top_nodes)
            sub_total = sum(d for _, d in sub_nodes)
            print(f"  TOP level count={len(top_nodes)} total_ms={top_total:.1f}")
            print(f"  SUB  level count={len(sub_nodes)} total_ms={sub_total:.1f}")
            if len(top_nodes) > 1:
                print("  ⚠️  BUG: multiple top-level _agent nodes!")
            print(f"  e2e 计算值={(top_total if top_nodes else sub_total):.1f}")

asyncio.run(main())
