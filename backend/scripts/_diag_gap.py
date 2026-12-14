"""对比：agent trace e2e_ms vs sys_api_log 真实耗时 vs 用户体感延迟"""
import asyncio, sys, json
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # 1. 取最近 20 条 Agent 消息
        r = await db.execute(text("""
            SELECT m.id, m.created_at, m.session_id, m.agent_trace,
                   (SELECT duration_ms FROM sys_api_log 
                    WHERE url LIKE '%/chat/stream%' 
                    AND request_time <= m.created_at
                    ORDER BY request_time DESC LIMIT 1) as api_duration_ms,
                   (SELECT request_time FROM sys_api_log 
                    WHERE url LIKE '%/chat/stream%' 
                    AND request_time <= m.created_at
                    ORDER BY request_time DESC LIMIT 1) as api_request_time
            FROM chat_message m
            WHERE m.role='assistant' AND m.agent_trace IS NOT NULL
              AND m.id >= 2020
            ORDER BY m.id DESC
        """))
        rows = r.fetchall()

    print("=" * 80)
    print("  Agent e2e (trace) vs API log vs 用户体感")
    print("=" * 80)

    for mid, created_at, sid, trace_raw, api_dur, api_time in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue

        # 算 e2e（和 stage-latency 一致的逻辑）
        top = {}
        for t in trace:
            if not isinstance(t, dict): continue
            node = t.get("node","")
            d = t.get("detail") or {}
            dur = d.get("duration_ms")
            if isinstance(node, str) and node.endswith("_agent") and "status" in d and isinstance(dur, (int,float)):
                df = float(dur)
                if df > top.get(node, 0): top[node] = df
        e2e = sum(top.values())

        # flow
        nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
        install = any("install_agent" in n for n in nodes)
        quote = any("quote_agent" in n for n in nodes)
        flow = "install" if install else "quote" if quote else "other"

        diff = (api_dur - e2e) if api_dur and e2e else None
        print(f"\nmsg_id={mid}  flow={flow}")
        print(f"  agent trace e2e      = {e2e:>8.1f}ms ({e2e/1000:.2f}s)  来源={top}")
        print(f"  sys_api_log duration = {str(api_dur):>8s}ms" if api_dur else f"  sys_api_log duration = 未找到")
        if diff is not None:
            marker = "⚠️" if diff > 1000 else "✅"
            print(f"  gap (api - trace)    = {diff:>8.1f}ms ({diff/1000:.2f}s) {marker}")

    print("\n" + "=" * 80)
    print("  汇总：gap = api_duration_ms - e2e_trace_ms")
    print("  gap 就是用户体感'等答案时间'与观测看板的差值")
    print("=" * 80)

asyncio.run(main())
