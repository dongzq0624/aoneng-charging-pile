"""精确复刻 stage-latency API 的 e2e 计算 vs 脚本计算，逐消息对比"""
import asyncio, sys, json, math
sys.path.insert(0, ".")

def _percentile(sorted_vals, p):
    if not sorted_vals: return 0
    k = (len(sorted_vals) - 1) * p / 100
    f = math.floor(k); c = math.ceil(k)
    if f == c: return sorted_vals[int(k)]
    return round(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f), 2)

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

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text
    from datetime import datetime, timedelta

    async with AsyncSessionLocal() as db:
        since = datetime.now() - timedelta(days=7)
        r = await db.execute(text("""
            SELECT id, agent_trace FROM chat_message 
            WHERE role='assistant' AND agent_trace IS NOT NULL
              AND created_at >= :since
            ORDER BY id ASC
        """), {"since": since})
        rows = r.fetchall()

    print("=" * 70)
    print("  逐消息 e2e 计算：API 逻辑 vs 脚本逻辑")
    print("=" * 70)

    e2e_api_style = []
    e2e_simple = []

    for mid, trace_raw in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue

        nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
        flow = _classify_flow(nodes)
        is_rag = (flow == "知识问答(RAG)")

        # ── API style (stage-latency 内部 L302-338) ──
        top_by_name_api = {}
        sub_total_api = 0.0
        for entry in trace:
            if not isinstance(entry, dict): continue
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict): continue
            dur = detail.get("duration_ms")
            if dur is None or not isinstance(dur, (int, float)): continue
            node = entry.get("node", "")
            if isinstance(node, str) and node.endswith("_agent") and "status" in detail:
                d = float(dur)
                if d > top_by_name_api.get(node, 0): top_by_name_api[node] = d
            else:
                sub_total_api += float(dur)
        # ⚠️ API 对 top_by_name 优先（有就用，没有才用 sub_total 降级）
        if top_by_name_api:
            e2e_api = sum(top_by_name_api.values())
        else:
            e2e_api = sub_total_api

        # ── Simple (agent-overview / 我的脚本) ──
        top_simple = {}
        for t in trace:
            if not isinstance(t, dict): continue
            node = t.get("node","")
            d = t.get("detail") or {}
            dur = d.get("duration_ms")
            if isinstance(node, str) and node.endswith("_agent") and "status" in d and isinstance(dur, (int,float)):
                df = float(dur)
                if df > top_simple.get(node, 0): top_simple[node] = df
        e2e_s = sum(top_simple.values())

        # API 里的 sub_total 降级会把所有非顶层 *_agent 的 duration 也加进去
        print(f"\nmsg_id={mid} flow={flow:12s} is_rag={is_rag}")
        print(f"  top_by_name_api = {top_by_name_api}")
        print(f"  sub_total_api   = {sub_total_api:.1f}ms")
        print(f"  e2e_api_style   = {e2e_api:.1f}ms")
        print(f"  e2e_simple      = {e2e_s:.1f}ms")
        print(f"  ⚠️ 差异原因    = {'API 用 top→有值' if top_by_name_api else '⚠️ API 降级用 sub_total（加了子节点！）'}")

        if not is_rag:
            e2e_api_style.append(e2e_api)
            e2e_simple.append(e2e_s)

    print("\n" + "=" * 70)
    print("  汇总对比（非 RAG 流程）")
    print("=" * 70)

    def stat(name, vals):
        if not vals:
            print(f"  {name}: 无数据")
            return
        s = sorted(vals)
        avg = sum(s)/len(s)
        print(f"  {name}: count={len(s)}  avg={avg:.1f}ms  p95={_percentile(s,95):.1f}ms  max={s[-1]:.1f}ms")

    stat("API style e2e", e2e_api_style)
    stat("Simple e2e   ", e2e_simple)

    # 差值
    if e2e_api_style and e2e_simple:
        diff = [a - s for a, s in zip(e2e_api_style, e2e_simple)]
        print(f"\n  e2e_api - e2e_simple 差值分析:")
        for i, (d, a, s) in enumerate(zip(diff, e2e_api_style, e2e_simple)):
            print(f"    消息#{i+1}: api={a:.1f}  simple={s:.1f}  diff=+{d:.1f}ms  {'⚠️ 降级触发!' if d > 1 else ''}")

asyncio.run(main())
