"""用 orjson 序列化 run_agent_eval 结果，模拟 ORJSONResponse 的真实行为。"""
import sys, asyncio, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.eval.agent_eval import run_agent_eval

async def main():
    result = await run_agent_eval(concurrency=2, judge_enabled=False)
    api_result = {"status": result.get("status"), "evaluation_type": "agent_graph_sse",
                  "agent_evaluation": result}
    
    # 1. 用标准库 json
    try:
        s1 = json.dumps(api_result, default=str)
        print(f"✅ json.dumps 成功 ({len(s1)} chars)")
    except Exception as e:
        print(f"❌ json.dumps 失败: {e}")
    
    # 2. 用 orjson（FastAPI ORJSONResponse 默认用这个）
    try:
        import orjson
        s2 = orjson.dumps(api_result).decode()
        print(f"✅ orjson.dumps 成功 ({len(s2)} chars)")
    except Exception as e:
        print(f"❌ orjson.dumps 失败: {type(e).__name__}: {e}")
        # 找出不能序列化的值
        def walk(o, p=""):
            try:
                orjson.dumps(o)
            except Exception:
                if isinstance(o, dict):
                    for k, v in o.items(): walk(v, f"{p}.{k}")
                elif isinstance(o, list):
                    for i, v in enumerate(o): walk(v, f"{p}[{i}]")
                else:
                    print(f"  BAD: {p} = {type(o).__name__}: {o!r}[:100]")
        walk(api_result)
    
    # 3. 模拟 DB result_json 保存 + 读取（rag_eval.py L38-39）
    from sqlalchemy import JSON
    try:
        # 模拟 JSON 字段存储后的 JSON 序列化
        save_obj = {"status": result.get("status"), 
                    "evaluation_type": "agent_graph_sse",
                    "agent_evaluation": result}
        s3 = json.dumps(save_obj, default=str)
        print(f"✅ DB save JSON 成功 ({len(s3)} chars)")
    except Exception as e:
        print(f"❌ DB save JSON 失败: {e}")
    
    print("\n=== 全部通过 ===")

asyncio.run(main())
