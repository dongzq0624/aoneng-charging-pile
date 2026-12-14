"""用 FastAPI TestClient 直接打 agent eval 端点，看真实 HTTP 响应。"""
import sys, asyncio, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

# 先确保 backend/main.py 能 import
from fastapi.testclient import TestClient

# 设置好 env
import os
os.environ.setdefault("AONENG_DATA_DIR", str(Path(__file__).parent.parent.parent / "data"))

from app.main import app
from app.core.database import AsyncSessionLocal
from app.models.db.user import User
from sqlalchemy import select

async def get_or_create_token():
    """找一个用户生成 token（绕过前端 auth）。"""
    from app.core.security import create_access_token
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).limit(1))).scalar_one_or_none()
        if not user:
            # 创建一个
            user = User(username="diag", is_active=True, role="admin")
            db.add(user)
            await db.commit()
            await db.refresh(user)
        token = create_access_token(subject=str(user.id))
        return token

async def main():
    token = await get_or_create_token()
    print(f"token={token[:30]}...")
    
    client = TestClient(app, raise_server_exceptions=False)
    
    # 触发 agent eval（judge=false 加速）
    print("\nPOST /rag-eval/agent/run ...")
    resp = client.post(
        "/api/rag-eval/agent/run?concurrency=1&judge=false",
        headers={"Authorization": f"Bearer {token}"},
        timeout=300,
    )
    print(f"HTTP {resp.status_code}")
    
    # 解析 ORJSON body
    try:
        body = resp.json()
    except Exception as e:
        print(f"❌ resp.json() 失败: {e}")
        print(f"resp.text 前500字符: {resp.text[:500]}")
        return
    
    print(f"code={body.get('code')}, message={body.get('message')}")
    d = body.get("data", {})
    print(f"data keys: {list(d.keys())}")
    print(f"status={d.get('status')}, total={d.get('total')}, record_id={d.get('record_id')}")
    
    # 直接序列化整个 body 到 JSON string 再 parse 回来（模拟前端行为）
    s = json.dumps(body, ensure_ascii=False)
    s2 = json.loads(s)
    print(f"\n✅ 完整 JSON round-trip 成功 ({len(s)} 字符)")
    
    # 前端访问的关键路径
    metrics = s2.get("data", {}).get("metrics", {})
    for key in ["case_success_rate", "intent_accuracy", "route_path_accuracy", 
                "forbidden_node_compliance", "permission_boundary_compliance"]:
        v = metrics.get(key)
        mean = v.get("mean") if isinstance(v, dict) else v
        print(f"  metrics[{key}].mean = {mean!r}")
    
    # 再调详情端点看 DB 读出后的数据
    rid = d.get("record_id")
    if rid:
        print(f"\nGET /rag-eval/detail/{rid} ...")
        resp2 = client.get(
            f"/api/rag-eval/detail/{rid}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
        print(f"HTTP {resp2.status_code}")
        body2 = resp2.json()
        ae = (body2.get("data") or {}).get("agent_evaluation", {})
        print(f"detail agent_evaluation keys: {list(ae.keys())}")
        print(f"  by_scenario keys: {list((ae.get('by_scenario') or {}).keys())}")

asyncio.run(main())
