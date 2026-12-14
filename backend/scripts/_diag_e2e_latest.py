import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text("""
            SELECT id, agent_trace FROM chat_message 
            WHERE role='assistant' AND agent_trace IS NOT NULL
            ORDER BY id DESC LIMIT 15
        """))
        rows = r.fetchall()

    print("=" * 70)
    print("  最新 15 条消息 trace：planner_agent 完整性检查")
    print("=" * 70)

    # e2e 验算复刻后端逻辑
    e2e_times = []
    for (mid, trace_raw) in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue

        top_by_name = {}
        print(f"\n--- msg_id={mid} ---")
        for t in trace:
            if not isinstance(t, dict): continue
            node = t.get("node","")
            d = t.get("detail") or {}
            dur = d.get("duration_ms")
            has_status = "status" in d
            is_top = isinstance(node, str) and node.endswith("_agent") and has_status and isinstance(dur, (int,float))

            marker = ""
            if node == "planner_agent":
                marker = " ← planner"
            if is_top: marker += " ⭐ TOP_E2E"

            dur_str = f"{dur:>10.1f}" if isinstance(dur, (int,float)) else f"{str(dur):>10s}"
            print(f"  {node:35s} dur={dur_str}  status={str(d.get('status')):>8s}  hasStatus={has_status}{marker}")

            if is_top:
                d_f = float(dur)
                if d_f > top_by_name.get(node, 0): top_by_name[node] = d_f

        e2e_ms = sum(top_by_name.values())
        if e2e_ms > 0: e2e_times.append(e2e_ms)
        print(f"  → top_by_name={top_by_name}  e2e_calc={e2e_ms:.1f}ms")

    print("\n" + "=" * 70)
    print(f"  e2e_times count={len(e2e_times)}")
    if e2e_times:
        avg = sum(e2e_times)/len(e2e_times)
        import statistics
        et = sorted(e2e_times)
        p95_idx = min(int(len(et)*0.95), len(et)-1)
        p95 = et[p95_idx]
        slow = sum(1 for e in et if e > 5000)
        print(f"  avg={avg:.1f}ms ({avg/1000:.2f}s)")
        print(f"  p95={p95:.1f}ms ({p95/1000:.2f}s)")
        print(f"  slow(>5s)={slow}/{len(et)} = {slow/len(et)*100:.1f}%")

asyncio.run(main())
