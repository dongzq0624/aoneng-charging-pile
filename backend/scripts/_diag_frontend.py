"""模拟前端完整流程：run_agent_eval → ORJSONResponse → JSON 反序列化 → 前端 computed 访问。"""
import sys, asyncio, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.eval.agent_eval import run_agent_eval

async def main():
    # 1. 跑 agent eval
    print("跑 run_agent_eval...")
    result = await run_agent_eval(concurrency=2, judge_enabled=False)
    
    # 2. 模拟 rag_eval.py API 层的处理
    api_result = {"status": result.get("status"), "evaluation_type": "agent_graph_sse",
                  "agent_evaluation": result}
    
    # 3. ORJSONResponse 序列化（FastAPI 默认用 ORJSONResponse）
    try:
        # ORJSON 比 json 更严格，用 json 模拟
        serialized = json.dumps(api_result, default=str, ensure_ascii=False)
    except TypeError as e:
        print(f"❌ json.dumps 失败: {e}")
        # 递归找问题值
        def walk(o, p=""):
            if isinstance(o, dict):
                for k, v in o.items(): walk(v, f"{p}.{k}")
            elif isinstance(o, list):
                for i, v in enumerate(o): walk(v, f"{p}[{i}]")
            elif not isinstance(o, (str, int, float, bool, type(None))):
                print(f"  BAD: {p} = {type(o).__name__}")
        walk(api_result)
        return
    
    # 4. 前端 JSON.parse 等价
    parsed = json.loads(serialized)
    
    # 5. 前端 AgentEval.vue 里的 computed 访问
    ae = parsed.get("agent_evaluation", {})
    metrics = ae.get("metrics", {})
    
    print(f"\n=== 模拟前端访问 ===")
    
    # routeCards 的 key
    for key in ["intent_accuracy", "route_path_accuracy", "forbidden_node_compliance", 
                "permission_boundary_compliance"]:
        v = metrics.get(key)
        mean = v.get("mean") if isinstance(v, dict) else v
        print(f"  metrics[{key!r}] = {v!r} → mean={mean!r}")
    
    # by_scenario
    print(f"\n=== by_scenario ===")
    bs = ae.get("by_scenario", {})
    for scenario, v in bs.items():
        csr = v.get("case_success_rate")
        mean = csr.get("mean") if isinstance(csr, dict) else csr
        evaluated = v.get("evaluated")
        print(f"  {scenario}: csr={csr!r} → mean={mean!r}, evaluated={evaluated}, ok={mean * evaluated if mean is not None and evaluated else '?'}")
    
    # by_category
    print(f"\n=== by_category ===")
    bc = ae.get("by_category", {})
    for cat, v in bc.items():
        csr = v.get("case_success_rate")
        mean = csr.get("mean") if isinstance(csr, dict) else csr
        evaluated = v.get("evaluated")
        print(f"  {cat}: csr={csr!r} → mean={mean!r}, evaluated={evaluated}, ok={mean * evaluated if mean is not None and evaluated else '?'}")
    
    # 检查 bad_cases 里有没有 failed_checks 字段
    print(f"\n=== bad_cases ===")
    bc_list = ae.get("bad_cases", [])
    for row in bc_list:
        print(f"  {row.get('id')}: status={row.get('status')}, failed_checks={row.get('failed_checks')}")
    
    # 最后：检查整个 JSON 有没有 undefined 等价物
    print(f"\n=== JSON 完整性检查 ===")
    has_null_none = False
    def find_nulls(o, p=""):
        nonlocal has_null_none
        if o is None:
            print(f"  NULL: {p}")
            has_null_none = True
        elif isinstance(o, dict):
            for k, v in o.items(): find_nulls(v, f"{p}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o): find_nulls(v, f"{p}[{i}]")
    find_nulls(parsed)
    print(f"  有 None 值: {has_null_none}")
    print(f"  by_scenario keys: {list(bs.keys())}")
    print(f"  by_category keys: {list(bc.keys())}")
    print(f"  status_counts: {ae.get('status_counts')}")
    
    print("\n✅ 完整模拟通过！")

asyncio.run(main())
