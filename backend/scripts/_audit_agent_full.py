"""Agent 观测看板全指标验算脚本。
直接从 chat_message 表取数据，跑一遍完整的聚合逻辑，
然后逐项打印计算值（用于与 API 返回值交叉验证）。
"""
import asyncio, sys, json, math
sys.path.insert(0, ".")

# ── 以下函数全部复刻 rag_observability.py 的逻辑 ──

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
    if len(sorted_vals) == 1: return sorted_vals[0]
    k = (len(sorted_vals) - 1) * p / 100
    f = math.floor(k); c = math.ceil(k)
    if f == c: return sorted_vals[int(k)]
    return round(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f), 2)

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    print("=" * 72)
    print("  AGENT 观测看板 全指标验算（直接从 DB 实时计算）")
    print("=" * 72)

    async with AsyncSessionLocal() as db:
        r = await db.execute(text("""
            SELECT id, agent_trace FROM chat_message 
            WHERE role='assistant' AND agent_trace IS NOT NULL
            ORDER BY id ASC
        """))
        rows = [(mid, t) for mid, t in r.fetchall()]

    # ── 初始化所有计数器 ──
    intent_counts = {}
    confidence_vals = []
    source_counts = {}
    llm_verified_total = llm_verified_true = 0

    missing_slot_counts = {}
    install_missing = 0
    install_flows = 0
    clarify_msgs = 0

    cap_evaluated = 0
    cap_ok = 0
    cap_fail_reasons = {}
    calc_mode_counts = {}
    n_max_vals = []
    scenario_counts = {}
    variant_planner_msgs = 0
    recommended_label_counts = {}
    heatmap_tf_bins = {}
    heatmap_sp_bins = {}
    heatmap_combo = {}

    QUOTE_FAILURE = {"no_input", "no_sku", "sku_not_found", "calc_error", "variant_not_found", "variant_empty"}
    QUOTE_PENDING = {"match", "match_from_slots"}
    quote_attempted_msgs = 0
    quote_success_msgs = 0
    quote_pending_msgs = 0
    quote_failed_msgs = 0
    quote_fail_reasons = {}
    quote_amounts = []
    quote_pdf = 0

    e2e_times = []          # ← stage-latency e2e
    stage_durations = {}     # node_name → [durations]
    slow_count = 0
    E2E_SLOW = 8000.0

    message_count = 0
    ROW = 0

    for mid, trace_raw in rows:
        ROW += 1
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue

        nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
        flow = _classify_flow(nodes)
        if flow == "知识问答(RAG)": continue

        message_count += 1

        msg_has_install = False
        msg_install_missing = False
        msg_has_clarify = False
        msg_has_quote = False
        msg_quote_success = False
        msg_quote_fail = set()
        msg_quote_amount = None
        msg_quote_pdf = False

        # ── e2e 计算（复刻 _extract_trace_metrics）──
        top_by_name = {}
        for t in trace:
            if not isinstance(t, dict): continue
            node = t.get("node","")
            d = t.get("detail") or {}
            dur = d.get("duration_ms")
            if isinstance(dur, (int, float)):
                if isinstance(node, str) and node.endswith("_agent") and "status" in d:
                    dur_f = float(dur)
                    if dur_f > top_by_name.get(node, 0):
                        top_by_name[node] = dur_f
                # 同时收集 stage 级别的 duration_ms
                if isinstance(node, str):
                    stage_durations.setdefault(node, []).append(float(dur))

        e2e_ms = sum(top_by_name.values())
        e2e_times.append(e2e_ms)
        if e2e_ms > E2E_SLOW: slow_count += 1

        for entry in trace:
            if not isinstance(entry, dict): continue
            node = entry.get("node","")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict): continue

            # planner
            if node == "planner_agent":
                intent = detail.get("intent")
                if isinstance(intent, str): intent_counts[intent] = intent_counts.get(intent, 0) + 1
                conf = detail.get("confidence")
                if isinstance(conf, (int, float)): confidence_vals.append(float(conf))
                src = detail.get("source")
                if isinstance(src, str): source_counts[src] = source_counts.get(src, 0) + 1
                if "llm_verified" in detail:
                    llm_verified_total += 1
                    if detail.get("llm_verified"): llm_verified_true += 1

            # install validate
            elif node == "install_agent.validate":
                msg_has_install = True; msg_install_missing = True
                for s in detail.get("missing") or []:
                    if isinstance(s, str): missing_slot_counts[s] = missing_slot_counts.get(s, 0) + 1

            elif node == "install_agent":
                msg_has_install = True
                mode = detail.get("mode")
                if isinstance(mode, str): calc_mode_counts[mode] = calc_mode_counts.get(mode, 0) + 1
                nm = detail.get("n_max")
                if isinstance(nm, (int, float)): n_max_vals.append(float(nm))
                sc = detail.get("scenario")
                if isinstance(sc, str): scenario_counts[sc] = scenario_counts.get(sc, 0) + 1

            elif node == "install_agent.report":
                co = detail.get("capacity_ok")
                if isinstance(co, bool):
                    cap_evaluated += 1
                    if co: cap_ok += 1
                    else: cap_fail_reasons["容量超限"] = cap_fail_reasons.get("容量超限", 0) + 1

                tf = detail.get("transformer_kva") or detail.get("S") or 0
                sp = detail.get("parking_spots") or 0
                mode = detail.get("mode")
                sc = detail.get("scenario") or "residential"
                nm = detail.get("n_max")

                if isinstance(mode, str):
                    calc_mode_counts[mode] = calc_mode_counts.get(mode, 0) + 1
                    if mode == "variant_planner": variant_planner_msgs += 1
                if isinstance(nm, (int, float)): n_max_vals.append(float(nm))
                scenario_counts[sc] = scenario_counts.get(sc, 0) + 1

                rec = detail.get("recommended")
                if isinstance(rec, str): recommended_label_counts[rec] = recommended_label_counts.get(rec, 0) + 1

                # tf bin
                if isinstance(tf, (int, float)) and tf > 0:
                    if tf <= 500: tf_bin = "≤500"
                    elif tf <= 1000: tf_bin = "500-1000"
                    elif tf <= 2000: tf_bin = "1000-2000"
                    elif tf <= 5000: tf_bin = "2000-5000"
                    else: tf_bin = ">5000"
                    heatmap_tf_bins[tf_bin] = heatmap_tf_bins.get(tf_bin, 0) + 1
                else: tf_bin = "未知"

                if isinstance(sp, (int, float)) and sp > 0:
                    if sp <= 20: sp_bin = "≤20"
                    elif sp <= 50: sp_bin = "21-50"
                    elif sp <= 100: sp_bin = "51-100"
                    elif sp <= 200: sp_bin = "101-200"
                    else: sp_bin = ">200"
                    heatmap_sp_bins[sp_bin] = heatmap_sp_bins.get(sp_bin, 0) + 1
                else: sp_bin = "未知"
                heatmap_combo[(tf_bin, sp_bin)] = heatmap_combo.get((tf_bin, sp_bin), 0) + 1

            elif node == "install_agent.engine":
                mode = detail.get("mode")
                if isinstance(mode, str) and mode == "variant_planner": variant_planner_msgs += 1
            elif node == "install_agent.engine_error":
                msg_has_install = True
            elif node == "clarify_agent":
                msg_has_clarify = True
                for s in detail.get("missing") or []:
                    if isinstance(s, str): missing_slot_counts[s] = missing_slot_counts.get(s, 0) + 1
            elif node == "quote_agent":
                msg_has_quote = True; msg_quote_success = True
                amt = detail.get("amount_yuan")
                if isinstance(amt, (int, float)): msg_quote_amount = float(amt)
                if detail.get("pdf_generated"): msg_quote_pdf = True
            elif isinstance(node, str) and node.startswith("quote_agent."):
                msg_has_quote = True
                reason = node.split(".", 1)[1]
                if reason in QUOTE_FAILURE: msg_quote_fail.add(reason)

        # 消息级汇总
        if msg_has_install:
            install_flows += 1
            if msg_install_missing: install_missing += 1
        if msg_has_clarify: clarify_msgs += 1
        if msg_has_quote:
            quote_attempted_msgs += 1
            if msg_quote_success:
                quote_success_msgs += 1
                if msg_quote_amount is not None: quote_amounts.append(msg_quote_amount)
                if msg_quote_pdf: quote_pdf += 1
            else:
                failed_reasons = msg_quote_fail - QUOTE_PENDING
                if failed_reasons:
                    quote_failed_msgs += 1
                    for r in failed_reasons:
                        quote_fail_reasons[r] = quote_fail_reasons.get(r, 0) + 1
                elif msg_quote_fail & QUOTE_PENDING:
                    quote_pending_msgs += 1

    # ── 打印验算结果 ──
    print(f"\n总 assistant 消息数: {ROW}  Agent 流程消息: {message_count}")
    print("-" * 72)

    # 1. Routing
    intent_total = sum(intent_counts.values())
    print(f"\n【KPI 1: 路由置信度】confidence_vals={len(confidence_vals)} 条")
    if confidence_vals:
        avg = sum(confidence_vals) / len(confidence_vals)
        print(f"  avg={avg:.4f}  ({avg*100:.1f}%)")
    else:
        print("  ❌ confidence_vals 为空")

    print(f"\n【图表: 意图路由分布】intent_total={intent_total}")
    for k, v in sorted(intent_counts.items(), key=lambda x: -x[1]):
        print(f"  {k:25s} {v:3d}  ({v/max(1,intent_total)*100:.1f}%)")

    print(f"\n【来源分布】")
    for k, v in sorted(source_counts.items(), key=lambda x: -x[1]):
        print(f"  {k:20s} {v}")
    if llm_verified_total:
        print(f"  llm_verified_rate={llm_verified_true}/{llm_verified_total}={llm_verified_true/llm_verified_total:.2%}")

    # 2. Slots
    print(f"\n【槽位缺失】install_missing_rate={install_missing}/{install_flows}={install_missing/max(1,install_flows):.2%}")
    print(f"【澄清触发】clarify_trigger_rate={clarify_msgs}/{message_count}={clarify_msgs/max(1,message_count):.2%}")
    print(f"  missing_slot_counts: {dict(sorted(missing_slot_counts.items(), key=lambda x:-x[1])[:8])}")

    # 3. Capacity
    print(f"\n【KPI 2: 容量通过率】cap_ok={cap_ok}/{cap_evaluated}={cap_ok/max(1,cap_evaluated):.2%}")
    print(f"  calc_mode: {dict(sorted(calc_mode_counts.items(), key=lambda x:-x[1]))}")
    print(f"  scenario_top: {dict(sorted(scenario_counts.items(), key=lambda x:-x[1])[:8])}")
    print(f"  variant_planner_rate={variant_planner_msgs}/{cap_evaluated}={variant_planner_msgs/max(1,cap_evaluated):.2%}")
    print(f"  recommended: {dict(sorted(recommended_label_counts.items(), key=lambda x:-x[1]))}")
    print(f"  fail_reasons: {dict(cap_fail_reasons)}")
    if n_max_vals:
        nv = sorted(n_max_vals)
        print(f"  n_max avg={sum(nv)/len(nv):.1f}  p50={nv[len(nv)//2]:.1f}  p90={nv[int(len(nv)*0.9)]:.1f}  len={len(nv)}")

    print(f"\n【槽位热力图】")
    print(f"  tf_bins: {dict(sorted(heatmap_tf_bins.items()))}")
    print(f"  sp_bins: {dict(sorted(heatmap_sp_bins.items()))}")
    for (t,s), c in sorted(heatmap_combo.items()):
        print(f"  ({t}, {s}): {c}")

    # 4. Quote
    print(f"\n【KPI 3: 报价成功率】")
    denom = quote_success_msgs + quote_failed_msgs
    print(f"  success={quote_success_msgs}  failed={quote_failed_msgs}  pending={quote_pending_msgs}  attempted={quote_attempted_msgs}")
    print(f"  success_rate={quote_success_msgs}/{denom}={quote_success_msgs/max(1,denom):.2%}")
    print(f"  pdf_rate={quote_pdf}/{quote_success_msgs}={quote_pdf/max(1,quote_success_msgs):.2%}")
    if quote_amounts:
        print(f"  amount_avg={sum(quote_amounts)/len(quote_amounts):.0f}  total={sum(quote_amounts):.0f}  count={len(quote_amounts)}")
    print(f"  fail_reasons: {dict(quote_fail_reasons)}")

    # 5. E2E Latency
    print(f"\n【KPI 4: 端到端耗时】e2e_times count={len(e2e_times)}")
    if e2e_times:
        et = sorted(e2e_times)
        avg = sum(et) / len(et)
        print(f"  avg={avg:.1f}ms ({avg/1000:.2f}s)")
        print(f"  p50={_percentile(et,50):.1f}ms  p95={_percentile(et,95):.1f}ms  max={et[-1]:.1f}ms")
        print(f"  slow_count={slow_count}  slow_rate={slow_count/len(et):.2%}")

        # 关键检查：planner_agent 有多少被计入？
        planner_in_top = sum(1 for t in e2e_times if top_by_name)  # 不准，换方式
    print(f"\n【E2E 构成检查】每条消息 top_by_name:")
    # 重新跑一次，打印每条的构成
    for mid, trace_raw in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue
        nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
        flow = _classify_flow(nodes)
        if flow == "知识问答(RAG)": continue

        top = {}
        planner_dur_in_trace = None
        planner_top_status = None
        for t in trace:
            if not isinstance(t, dict): continue
            node = t.get("node","")
            d = t.get("detail") or {}
            dur = d.get("duration_ms")
            if node == "planner_agent":
                planner_dur_in_trace = dur
                planner_top_status = d.get("status")
            if isinstance(dur, (int, float)):
                if isinstance(node, str) and node.endswith("_agent") and "status" in d:
                    dur_f = float(dur)
                    if dur_f > top.get(node, 0): top[node] = dur_f
        e2e = sum(top.values())
        print(f"  flow={flow:10s} planner.dur_in_trace={str(planner_dur_in_trace):>10s}  planner.status={str(planner_top_status):>6s}  top_by_name={top}  e2e={e2e:.1f}ms")

asyncio.run(main())
