import sys, asyncio, json, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent.graph import run_agent_stream
from app.eval.agent_eval import _parse_event, _ordered_subsequence, _path_value

_TOP_NODES = {"planner_agent", "install_agent", "quote_agent", "clarify_agent", "knowledge_agent"}

async def diag_one(case):
    full = []
    async for raw in run_agent_stream(
        query=case["query"], user_id=0,
        session_id=f"diag_{case['id']}",
        history=case.get("history"), mode="knowledge_qa",
        disable_semantic_cache=True, include_eval_evidence=True,
    ):
        full.append(raw)
    events = [_parse_event(r) for r in full]
    intent = next((d for e, d in events if e == "intent"), {}).get("intent")
    trace = [{"node": d.get("node"), "detail": d.get("detail") or {}} for e, d in events if e == "agent_trace"]
    actual_nodes = list(dict.fromkeys(
        item["node"] for item in trace if item.get("node") in _TOP_NODES))
    artifacts = [d for e, d in events if e == "artifact"]
    print(f"\n[{case['id']}]")
    print(f"  intent={intent}, expected={case['expected_intent']}")
    print(f"  actual_nodes={actual_nodes}, expected={case.get('expected_nodes')}")
    print(f"  artifacts types={[a.get('type') for a in artifacts]}")
    print(f"  expected_artifact_type={case.get('expected_artifact_type')}")
    print(f"  forbidden_nodes={case.get('forbidden_nodes')}")
    print(f"  artifact_minimums={case.get('artifact_minimums')}")
    print(f"  artifact_assertions={case.get('artifact_assertions')}")
    print(f"  artifact_non_empty={case.get('artifact_non_empty')}")
    # 跑 checks
    try:
        checks = {"intent_match": intent == case["expected_intent"]}
        expected_nodes = case.get("expected_nodes") or []
        expected_artifact_type = case.get("expected_artifact_type")
        forbidden_nodes = case.get("forbidden_nodes") or []
        if expected_nodes:
            checks["expected_nodes_present"] = _ordered_subsequence(expected_nodes, actual_nodes)
        if forbidden_nodes:
            checks["forbidden_nodes_absent"] = not any(node in actual_nodes for node in forbidden_nodes)
        if expected_artifact_type:
            checks["artifact_type_match"] = any(a.get("type") == expected_artifact_type for a in artifacts)
            artifact = next((a for a in artifacts if a.get("type") == expected_artifact_type), {})
            for key, minimum in (case.get("artifact_minimums") or {}).items():
                value = _path_value(artifact, key)
                checks[f"artifact_minimum.{key}"] = isinstance(value, (int, float)) and value >= minimum
            for key in case.get("artifact_non_empty") or []:
                value = _path_value(artifact, key)
                checks[f"artifact_non_empty.{key}"] = value is not None and value != "" and value != [] and value != {}
            for key, expected in (case.get("artifact_assertions") or {}).items():
                value = _path_value(artifact, key)
                checks[f"artifact.{key}"] = value == expected
        print(f"  checks={json.dumps(checks, default=str)}")
        failed = [k for k, v in checks.items() if not v]
        print(f"  failed_checks={failed}")
    except Exception as e:
        print(f"  EXCEPTION in checks: {e}")
        traceback.print_exc()

async def main():
    path = Path(__file__).parent.parent / "app" / "eval" / "dataset" / "agent_scenarios.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    for c in cases:
        if c["id"] in ("ea_02_intent_route_quote", "ea_04_intent_edge_case_ambiguous"):
            await diag_one(c)

asyncio.run(main())
