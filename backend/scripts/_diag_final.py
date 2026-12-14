import json, sys, asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent.graph import run_agent_stream
path = Path(__file__).parent.parent / "app" / "eval" / "dataset" / "agent_scenarios.json"
scenarios = json.loads(path.read_text(encoding="utf-8"))

async def run_one(sc):
    full = []
    async for evt in run_agent_stream(sc["query"], user_id=1, session_id=f"fix_{sc['id']}",
                                     history=sc.get("history")):
        full.append(evt)
    events = []
    for raw in full:
        en = ""
        for line in raw.split("\n"):
            if line.startswith("event:"):
                en = line.split(":", 1)[1].strip()
            if line.startswith("data:"):
                try: events.append((en, json.loads(line.split(":", 1)[1].strip())))
                except: pass
    artifacts = [e[1] for e in events if e[0] == "artifact"]
    print(f"\n[{sc['id']}] query: {sc['query'][:85]}")
    print(f"  artifacts:")
    for a in artifacts:
        print(f"    type={a.get('type')}")
        print(f"    ALL keys={sorted(a.keys())}")
        if a.get("type") == "capacity_report":
            for k in ("p_limit_kW", "capacity_ok", "n_max"):
                print(f"      {k}={a.get(k)}")

async def main():
    for sid in ("ea_07_install_capacity_basic_ok", "ea_09_install_capacity_insufficient", "ea_10_install_only_no_quote"):
        s = next(x for x in scenarios if x["id"] == sid)
        try: await run_one(s)
        except Exception as e: import traceback; traceback.print_exc()
asyncio.run(main())
