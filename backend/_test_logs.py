"""直接打运行中的 uvicorn (port 8000) 的真实 HTTP 请求。"""
import urllib.request, json, urllib.error

# 1. 登录拿 token
try:
    req = urllib.request.Request(
        "http://localhost:8000/api/auth/login",
        data=json.dumps({"username": "admin", "password": "123456"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        login_body = json.loads(resp.read())
        print("login OK, code:", login_body.get("code"))
        token = login_body["data"].get("token") or login_body["data"].get("access_token")
        print("token:", (token or "")[:30])
except urllib.error.HTTPError as e:
    print("login HTTP error:", e.code, e.read().decode()[:200])
    raise

# 2. 打 logs
try:
    req2 = urllib.request.Request(
        "http://localhost:8000/api/system/logs?page=1&page_size=10",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req2, timeout=5) as resp2:
        body2 = json.loads(resp2.read())
        print("logs OK, code:", body2.get("code"))
except urllib.error.HTTPError as e:
    print("logs HTTP error:", e.code)
    print("body:", e.read().decode()[:1000])
except Exception as e:
    print("logs exception:", type(e).__name__, e)
