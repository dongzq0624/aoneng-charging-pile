"""前端 chart option → 后端字段 映射校验。
直接读前端 AgentCharts.vue 的 optionFactory，手动代入后端真实值，
检查字段路径是否对得上。
"""
import asyncio, sys, json
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text("""
            SELECT agent_trace FROM chat_message 
            WHERE role='assistant' AND agent_trace IS NOT NULL
            ORDER BY id DESC LIMIT 20
        """))
        rows = r.fetchall()

    # 跑一遍后端完整聚合（调用函数）
    from app.api.v1.rag_observability import _agent_overview_impl
    result = await _agent_overview_impl(days=30)
    if result.get("code") != 200:
        print(f"API error: {result}")
        return
    o = result["data"]

    print("=" * 72)
    print("  后端 agent-overview 返回结构（精简）")
    print("=" * 72)

    def show(obj, prefix="", depth=0):
        if depth > 3: return
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, (dict, list)):
                    print(f"{prefix}{k}:")
                    show(v, prefix + "  ", depth + 1)
                else:
                    print(f"{prefix}{k} = {repr(v)[:80]}")
        elif isinstance(obj, list):
            if obj:
                print(f"{prefix}[0]: {json.dumps(obj[0], ensure_ascii=False)[:120]}")
                if len(obj) > 1: print(f"{prefix}... ({len(obj)} items)")
            else:
                print(f"{prefix}[]  (empty)")

    show(o)

    print("\n" + "=" * 72)
    print("  前端图表字段映射校验")
    print("=" * 72)

    # AgentCharts.vue 各图的数据依赖
    checks = [
        # (图名, 前端路径表达式, 应该读的值)
        ("意图饼图 intentPieOption",
         "agentOverview.routing.intent_distribution → .intent, .count, .pct",
         o["routing"]["intent_distribution"]),
        ("缺失槽位柱图 missingBarOption",
         "agentOverview.slots.missing_slot_top → .name, .count",
         o["slots"]["missing_slot_top"]),
        ("槽位热力图 heatmapOption",
         "agentOverview.capacity.tf_bins / sp_bins / slot_heatmap → .tf, .sp, .count",
         f"tf_bins={o['capacity']['tf_bins']}  sp_bins={o['capacity']['sp_bins']}  heatmap_count={len(o['capacity']['slot_heatmap'])}"),
        ("场景分布柱图 nmaxBarOption",
         "agentOverview.capacity.scenario_top → .name, .count",
         o["capacity"]["scenario_top"]),
        ("方案推荐环形 recPieOption",
         "agentOverview.capacity.recommended_distribution → .name, .count",
         o["capacity"]["recommended_distribution"]),
        ("报价漏斗 funnelOption",
         "agentOverview.quote → .attempted, .success, .pending, .pdf_rate",
         {k: o["quote"][k] for k in ["attempted", "success", "pending", "pdf_rate"]}),
        ("失败原因列表",
         "agentOverview.quote.failure_reasons → .name, .count",
         o["quote"]["failure_reasons"]),
    ]

    for name, path, actual in checks:
        status = "✅" if actual else "⚠️ empty"
        print(f"\n{status} {name}")
        print(f"    路径: {path}")
        print(f"    实际: {json.dumps(actual, ensure_ascii=False)[:150]}")

    # AgentKpiRow.vue 各 KPI
    print("\n" + "=" * 72)
    print("  KPI 卡校验")
    print("=" * 72)

    kpi_checks = [
        ("总调用量", "agentOverview.message_count", o["message_count"]),
        ("路由置信度", "agentOverview.routing.confidence_avg", f"{o['routing']['confidence_avg']} ({o['routing']['confidence_avg']*100:.1f}%)"),
        ("容量通过率", "agentOverview.capacity.ok_rate", f"{o['capacity']['ok_count']}/{o['capacity']['evaluated']}={o['capacity']['ok_rate']*100:.1f}%"),
        ("报价成功率", "agentOverview.quote.success_rate", f"{o['quote']['success']}/{o['quote']['success']+o['quote']['failed']}={o['quote']['success_rate']*100:.1f}%"),
        ("variant_planner_rate ⚠️ 分母 cap_evaluated",
         f"{o['capacity']['variant_planner_rate']}  理论值应≤100%",
         None),
    ]
    for name, expr, val in kpi_checks:
        print(f"  {name:25s} {expr}")
        if val is not None:
            print(f"    → {val}")

    # stage-latency
    from app.api.v1.rag_observability import _stage_latency_impl
    lat = await _stage_latency_impl(days=30, module="agent")
    print("\n" + "=" * 72)
    print("  Stage-Latency (agent module)")
    print("=" * 72)
    if lat.get("code") == 200:
        ld = lat["data"]
        print(f"  message_count = {ld.get('message_count')}")
        e2e = ld.get("e2e", {})
        print(f"  e2e.count = {e2e.get('count')}")
        print(f"  e2e.avg_ms = {e2e.get('avg_ms')}")
        print(f"  e2e.p95_ms = {e2e.get('p95_ms')}")
        print(f"  e2e.slow_rate = {e2e.get('slow_rate')}")
        stages = ld.get("stages", [])
        for s in stages:
            print(f"  stage={s.get('name'):30s} count={s.get('count'):3d} avg={s.get('avg_ms')}ms")
    else:
        print(f"  ERROR: {lat}")

asyncio.run(main())
