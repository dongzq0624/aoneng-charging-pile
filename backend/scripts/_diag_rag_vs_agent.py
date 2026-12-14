"""RAG 看板 vs Agent 看板：e2e 耗时口径对比（用真实 DB 数据演示）"""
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
    from sqlalchemy import text, func

    async with AsyncSessionLocal() as db:
        r = await db.execute(text("""
            SELECT m.id, m.agent_trace, a.duration_ms, a.url
            FROM chat_message m
            LEFT JOIN sys_api_log a ON a.url LIKE '%/chat/stream%'
                AND a.request_time <= m.created_at
                AND a.request_time >= DATE_SUB(m.created_at, INTERVAL 10 SECOND)
            WHERE m.role='assistant' AND m.agent_trace IS NOT NULL
            ORDER BY m.id ASC
        """))
        rows = r.fetchall()

    # API stage-latency 内部 e2e 计算逻辑（对两种 module 都一样的代码）
    # 关键：RAG 的 knowledge_agent 也带 status 字段，所以也会被 top_by_name 捕获
    def calc_e2e_api_style(trace):
        top_by_name = {}
        sub_total = 0.0
        for entry in trace:
            if not isinstance(entry, dict): continue
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict): continue
            dur = detail.get("duration_ms")
            if dur is None or not isinstance(dur, (int, float)): continue
            node = entry.get("node", "")
            if isinstance(node, str) and node.endswith("_agent") and "status" in detail:
                d = float(dur)
                if d > top_by_name.get(node, 0): top_by_name[node] = d
            else:
                sub_total += float(dur)
        return sum(top_by_name.values()) if top_by_name else sub_total

    rag_e2e = []
    agent_e2e = []
    rag_breakdown = []
    agent_breakdown = []

    for mid, trace_raw, api_dur, url in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue

        nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
        flow = _classify_flow(nodes)
        e2e = calc_e2e_api_style(trace)

        # 详细拆解：哪些 *_agent 节点被计入了
        top_nodes = {}
        for t in trace:
            if not isinstance(t, dict): continue
            node = t.get("node","")
            d = t.get("detail") or {}
            dur = d.get("duration_ms")
            if isinstance(node, str) and node.endswith("_agent") and "status" in d and isinstance(dur, (int,float)):
                df = float(dur)
                if df > top_nodes.get(node, 0): top_nodes[node] = df

        api_d = float(api_dur) if api_dur else None
        gap = (api_d - e2e) if api_d and e2e else None

        row_detail = {
            "mid": mid, "flow": flow, "e2e": e2e, "top_nodes": top_nodes,
            "api_dur": api_d, "gap": gap,
        }

        if flow == "知识问答(RAG)":
            rag_e2e.append(e2e)
            rag_breakdown.append(row_detail)
        else:
            agent_e2e.append(e2e)
            agent_breakdown.append(row_detail)

    # ── 逐行拆解展示 ──
    def show(label, vals, breakdowns):
        print(f"\n{'='*70}")
        print(f"  {label}  e2e_times: count={len(vals)}")
        print(f"{'='*70}")
        if vals:
            et = sorted(vals)
            avg = sum(et)/len(et)
            gap_vals = [b["gap"] for b in breakdowns if b["gap"] is not None]
            gap_avg = sum(gap_vals)/len(gap_vals) if gap_vals else 0
            print(f"  e2e avg  = {avg:.1f}ms ({avg/1000:.2f}s)  ← 观测看板展示的值")
            print(f"  e2e p95  = {_percentile(et,95):.1f}ms")
            print(f"  api avg  = {sum(b['api_dur'] for b in breakdowns if b['api_dur'])/len(breakdowns):.1f}ms  ← 用户真实体感")
            print(f"  gap avg  = {gap_avg:.1f}ms ({gap_avg/1000:.2f}s)  ← 打字机 sleep + 持久化")
            print()
            print(f"  {'msg_id':>7}  {'flow':14s}  {'e2e_ms':>8}  {'api_ms':>8}  {'gap_ms':>8}  top_nodes")
            print(f"  {'-'*7}  {'-'*14}  {'-'*8}  {'-'*8}  {'-'*8}  {'-'*40}")
            for b in sorted(breakdowns, key=lambda x: -x["e2e"]):
                top_str = " + ".join(f"{k}={v:.0f}" for k, v in b["top_nodes"].items()) or "(无顶层)"
                api_s = f"{b['api_dur']:.0f}" if b["api_dur"] else "?"
                gap_s = f"{b['gap']:.0f}" if b["gap"] is not None else "?"
                print(f"  {b['mid']:>7}  {b['flow']:14s}  {b['e2e']:>8.0f}  {api_s:>8}  {gap_s:>8}  {top_str}")

    show("🔵 RAG 观测看板 (module=rag)", rag_e2e, rag_breakdown)
    show("🟢 Agent 观测看板 (module=agent)", agent_e2e, agent_breakdown)

    print(f"\n{'='*70}")
    print(f"  口径差异总结")
    print(f"{'='*70}")
    print(f"""
  计算代码完全相同（stage-latency API 内部 e2e 循环）:
    for trace in rows:
        top_by_name = {node: d for node in trace 
                       if node.endswith("_agent") and "status" in detail}
        e2e = sum(top_by_name.values())

  但两个模块被捕获的 *_agent 节点类型不同:

  RAG 知识问答 (module=rag):
    顶层 *_agent 只有 knowledge_agent
    knowledge_agent.duration_ms = retrieve + rerank + generate 的总耗时
                                  （是 RAG 链路内部所有子节点的 wall-clock 总和）
    打字机 sleep 在 knowledge_agent.run() 内部（token streaming）
    → trace e2e ≈ api duration ≈ 用户体感  ✅ 口径一致！

  Agent 编排 (module=agent):
    顶层 *_agent 有 planner_agent + install_agent/quote_agent/clarify_agent
    每个 *_agent.duration_ms 只是 Agent.run() 函数内部执行时间
    打字机 sleep 在 graph.py stream 循环里（Agent.run() 返回之后）
    → trace e2e ≈ "Agent 编排耗时"
    → api duration = Agent 编排耗时 + 打字机 sleep + 持久化
    → gap 可达 10-20s ❌ 口径严重不一致！

  根因：knowledge_agent 自己实现了 token streaming（在 run() 内部），
       而 Agent 框架（planner/install/quote）把 answer return 出来后由
       graph.py 统一打字机输出。两者的 duration_ms 覆盖范围不同。
""")

asyncio.run(main())
