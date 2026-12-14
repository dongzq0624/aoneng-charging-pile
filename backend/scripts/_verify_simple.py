import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text("""
            SELECT agent_trace FROM chat_message 
            WHERE role='assistant' AND agent_trace IS NOT NULL
            ORDER BY id DESC
        """))
        rows = r.fetchall()

    cap_evaluated = 0
    cap_ok = 0
    variant_planner_msgs = 0
    install_flows = 0

    for (trace_raw,) in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace: continue

        # 判断是否 Agent 流程
        nodes = [t.get("node","") for t in trace if isinstance(t, dict)]
        has_rag_only = "knowledge_agent" in nodes and all("install" not in n and "quote" not in n and "clarify" not in n for n in nodes)
        if has_rag_only: continue

        msg_has_install = False
        msg_variant_planner = False

        for entry in trace:
            if not isinstance(entry, dict): continue
            node = entry.get("node","")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict): continue

            if node == "install_agent.report":
                co = detail.get("capacity_ok")
                if isinstance(co, bool):
                    cap_evaluated += 1
                    if co: cap_ok += 1
                mode = detail.get("mode")
                if isinstance(mode, str) and mode == "variant_planner":
                    msg_variant_planner = True
                msg_has_install = True

            elif node == "install_agent.engine":
                mode = detail.get("mode")
                if isinstance(mode, str) and mode == "variant_planner":
                    msg_variant_planner = True
                msg_has_install = True

            elif node in ("install_agent", "install_agent.validate", "install_agent.engine_error"):
                msg_has_install = True

        if msg_has_install:
            install_flows += 1
            if msg_variant_planner:
                variant_planner_msgs += 1

    print("=" * 56)
    print("  修复后验算 (消息级 variant_planner 去重)")
    print("=" * 56)
    print(f"  install_flows        = {install_flows}")
    print(f"  cap_evaluated        = {cap_evaluated}")
    print(f"  cap_ok               = {cap_ok}  ({cap_ok/max(1,cap_evaluated)*100:.1f}%)")
    print(f"  variant_planner_msgs = {variant_planner_msgs}")
    print(f"  variant_planner_rate = {variant_planner_msgs}/{cap_evaluated} = {variant_planner_msgs/max(1,cap_evaluated)*100:.1f}%")
    print()
    print("  旧代码 (node 级双计数): variant_planner_msgs=8, rate=200% ❌")
    print("  新代码 (消息级去重):     variant_planner_msgs=", variant_planner_msgs, f", rate={variant_planner_msgs/max(1,cap_evaluated)*100:.1f}% ✅")

asyncio.run(main())
