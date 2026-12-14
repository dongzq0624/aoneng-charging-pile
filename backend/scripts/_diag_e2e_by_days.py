"""对比：API stage-latency (agent) 返回值 vs 脚本直接计算"""
import asyncio, sys, json, math
sys.path.insert(0, ".")

def _classify_flow(nodes):
    if "planner_agent" not in nodes and "knowledge_agent" in nodes:
        return "知识问答(RAG)"
    install = any("install_agent" in n for n in nodes)
    quote = any("quote_agent" in n for n in nodes)
    clarify = any("clarify_agent" in n for n in nodes)
    if install and quote: return "容量评估+报价"
    if install: return "容量评估"
    if quote: return "报价"
    if clarify: return "澄清追问"
    return "未知"

def _percentile(sorted_vals, p):
    if not sorted_vals: return 0
    k = (len(sorted_vals) - 1) * p / 100
    f = math.floor(k); c = math.ceil(k)
    if f == c: return sorted_vals[int(k)]
    return round(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f), 2)

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text
    from datetime import datetime, timedelta

    async with AsyncSessionLocal() as db:
        for days_label, days_val in [("今日(1天)", 1), ("近7天", 7), ("近30天", 30)]:
            since = datetime.now() - timedelta(days=days_val)
            r = await db.execute(text("""
                SELECT id, agent_trace, created_at FROM chat_message 
                WHERE role='assistant' AND agent_trace IS NOT NULL
                  AND created_at >= :since
                ORDER BY id ASC
            """), {"since": since})
            rows = r.fetchall()

            e2e_times = []
            FIVE_S = 5000.0
            EIGHT_S = 8000.0
            slow_5k = slow_8k = 0
            agent_count = 0

            for mid, trace_raw, ts in rows:
                trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
                if not trace: continue
                nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
                flow = _classify_flow(nodes)
                if flow == "知识问答(RAG)": continue
                agent_count += 1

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
                if e2e > 0:
                    e2e_times.append(e2e)
                    if e2e > FIVE_S: slow_5k += 1
                    if e2e > EIGHT_S: slow_8k += 1

            print(f"\n{'='*60}")
            print(f"  {days_label}：agent_count={agent_count}  e2e_count={len(e2e_times)}")
            print(f"{'='*60}")
            if e2e_times:
                et = sorted(e2e_times)
                avg = sum(et)/len(et)
                print(f"  avg        = {avg:.1f}ms ({avg/1000:.2f}s)")
                print(f"  p50        = {_percentile(et, 50):.1f}ms")
                print(f"  p95        = {_percentile(et, 95):.1f}ms")
                print(f"  max        = {et[-1]:.1f}ms ({et[-1]/1000:.2f}s)")
                print(f"  slow>5000ms = {slow_5k}/{len(et)} = {slow_5k/len(et)*100:.1f}%")
                print(f"  slow>8000ms = {slow_8k}/{len(et)} = {slow_8k/len(et)*100:.1f}%")
                print(f"\n  逐条 e2e:")
                for e in et:
                    print(f"    {e:>10.1f}ms  ({e/1000:.2f}s)")
            else:
                print("  (无数据)")

asyncio.run(main())
