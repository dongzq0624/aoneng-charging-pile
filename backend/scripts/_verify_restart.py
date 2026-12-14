import asyncio, sys
sys.path.insert(0, ".")
async def main():
    # 直接复刻聚合逻辑跑，不用鉴权
    from app.api.v1.rag_observability import agent_overview
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text
    from app.models.db.chat import ChatMessage
    from sqlalchemy import select
    from datetime import datetime, timedelta
    from sqlalchemy.sql import func
    import json

    async with AsyncSessionLocal() as db:
        since = datetime.now() - timedelta(days=30)
        r = await db.execute(select(ChatMessage.agent_trace).where(
            ChatMessage.role == "assistant",
            ChatMessage.created_at >= since,
            ChatMessage.agent_trace.isnot(None),
        ))
        rows = [(t,) for (t,) in r.fetchall()]

    # 跑完整聚合
    from app.api.v1.rag_observability import _extract_trace_metrics, _classify_flow, _flow_to_module

    intent_counts = {}
    confidence_vals = []
    source_counts = {}
    llm_verified_true = llm_verified_total = 0
    missing_slot_counts = {}
    install_flows = 0
    install_missing = 0
    clarify_msgs = 0
    cap_evaluated = 0
    cap_ok = 0
    calc_mode_counts = {}
    n_max_vals = []
    scenario_counts = {}
    variant_planner_msgs = 0
    recommended_label_counts = {}
    cap_fail_reasons = {}
    quote_attempted_msgs = quote_success_msgs = quote_pending_msgs = quote_failed_msgs = 0
    quote_fail_reasons = {}

    QUOTE_FAILURE = {"no_input", "no_sku", "sku_not_found", "calc_error", "variant_not_found", "variant_empty"}
    QUOTE_PENDING = {"match", "match_from_slots"}

    message_count = 0
    for (trace_raw,) in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue
        m = _extract_trace_metrics(trace)
        if m["flow"] == "知识问答(RAG)": continue
        message_count += 1

        msg_has_quote = False; msg_quote_success = False; msg_quote_fail = set()
        msg_has_install = False; msg_install_missing = False; msg_variant_planner = False
        msg_has_clarify = False

        for entry in trace:
            if not isinstance(entry, dict): continue
            node = entry.get("node", "")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict): continue

            if node == "planner_agent":
                intent = detail.get("intent")
                if isinstance(intent, str): intent_counts[intent] = intent_counts.get(intent, 0) + 1
                conf = detail.get("confidence")
                if isinstance(conf, (int, float)): confidence_vals.append(float(conf))
            elif node == "install_agent.report":
                co = detail.get("capacity_ok")
                if isinstance(co, bool):
                    cap_evaluated += 1
                    if co: cap_ok += 1
                    else: cap_fail_reasons["容量超限"] = cap_fail_reasons.get("容量超限", 0) + 1
                mode = detail.get("mode")
                if isinstance(mode, str):
                    calc_mode_counts[mode] = calc_mode_counts.get(mode, 0) + 1
                    if mode == "variant_planner": msg_variant_planner = True
                rec = detail.get("recommended")
                if isinstance(rec, str): recommended_label_counts[rec] = recommended_label_counts.get(rec, 0) + 1
                msg_has_install = True
            elif node == "install_agent.engine":
                mode = detail.get("mode")
                if isinstance(mode, str) and mode == "variant_planner": msg_variant_planner = True
                msg_has_install = True
            elif node == "install_agent.validate":
                msg_has_install = True; msg_install_missing = True
            elif node == "install_agent.engine_error":
                msg_has_install = True
            elif node == "install_agent":
                msg_has_install = True
            elif node == "clarify_agent":
                msg_has_clarify = True
            elif node == "quote_agent":
                msg_has_quote = True; msg_quote_success = True
            elif isinstance(node, str) and node.startswith("quote_agent."):
                msg_has_quote = True
                reason = node.split(".", 1)[1]
                if reason in QUOTE_FAILURE: msg_quote_fail.add(reason)

        if msg_has_install:
            install_flows += 1
            if msg_install_missing: install_missing += 1
            if msg_variant_planner: variant_planner_msgs += 1
        if msg_has_clarify: clarify_msgs += 1
        if msg_has_quote:
            quote_attempted_msgs += 1
            if msg_quote_success: quote_success_msgs += 1
            else:
                failed_reasons = msg_quote_fail - QUOTE_PENDING
                if failed_reasons: quote_failed_msgs += 1
                elif msg_quote_fail & QUOTE_PENDING: quote_pending_msgs += 1

    print("=" * 60)
    print(f"  后端重启后验算 (新代码)")
    print("=" * 60)
    print(f"  message_count       = {message_count}")
    print(f"  confidence_avg      = {sum(confidence_vals)/max(1,len(confidence_vals)):.4f} ({sum(confidence_vals)/max(1,len(confidence_vals))*100:.1f}%)" if confidence_vals else "  confidence_avg      = 空")
    print(f"  cap_ok/cap_evaluated= {cap_ok}/{cap_evaluated} = {cap_ok/max(1,cap_evaluated)*100:.1f}%")
    print(f"  variant_planner_msgs= {variant_planner_msgs}  cap_evaluated= {cap_evaluated}  rate= {variant_planner_msgs/max(1,cap_evaluated)*100:.1f}%")
    print(f"  install_flows       = {install_flows}")
    print(f"  quote               success={quote_success_msgs}  failed={quote_failed_msgs}  pending={quote_pending_msgs}")
    print(f"  intent_counts       = {intent_counts}")
    print()
    print("  ✅ variant_planner_rate 应该 ≤ 100%  （之前是 200%）")
    print("  ✅ cap_ok 计数应该 ≤ cap_evaluated   （之前是对的，已确认）")

asyncio.run(main())
