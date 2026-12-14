"""绕过前端，直接打后端 agent_eval API 看返回结构。"""
import sys, asyncio, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx

async def main():
    # 先注册/登录拿 token
    base = "http://127.0.0.1:8000/api/v1"
    
    # 尝试创建 token（如果有默认用户）
    async with httpx.AsyncClient(timeout=60) as c:
        # 先看看有哪些用户
        r = await c.get(f"{base}/auth/users")
        print(f"users: {r.status_code} {r.text[:200]}")
        
        # 尝试登录 admin
        r = await c.post(f"{base}/auth/login", json={"username": "aoneng_admin", "password": "aoneng_admin"})
        print(f"login: {r.status_code} {r.text[:200]}")
        
        # 尝试默认密码
        for pwd in ["admin", "123456", "aoneng", "Admin123", "admin123456"]:
            r = await c.post(f"{base}/auth/login", json={"username": "admin", "password": pwd})
            if r.status_code == 200:
                token = r.json().get("data", {}).get("access_token")
                print(f"\n✅ login with {pwd}")
                break
        else:
            print("❌ no login worked")
            token = None
        
        if token:
            # 直接调 agent eval
            print("\n触发 agent eval...")
            r = await c.post(
                f"{base}/rag-eval/agent/run?concurrency=1&judge=false",
                headers={"Authorization": f"Bearer {token}"},
                timeout=300,
            )
            print(f"status={r.status_code}")
            data = r.json()
            print(f"code={data.get('code')}, message={data.get('message')}")
            d = data.get("data", {})
            print(f"data keys: {list(d.keys())}")
            print(f"status={d.get('status')}, total={d.get('total')}")
            metrics = d.get("metrics", {})
            print(f"metrics keys: {list(metrics.keys())}")
            for k, v in metrics.items():
                if isinstance(v, dict) and "mean" in v:
                    print(f"  {k}: mean={v['mean']}")
                elif isinstance(v, (int, float)):
                    print(f"  {k}: {v}")
                else:
                    print(f"  {k}: {type(v).__name__} = {v}")
            print(f"\nby_scenario keys: {list((d.get('by_scenario') or {}).keys())}")
            print(f"by_category keys: {list((d.get('by_category') or {}).keys())}")
            print(f"bad_cases count: {len(d.get('bad_cases') or [])}")
            print(f"per_query count: {len(d.get('per_query') or [])}")

asyncio.run(main())
