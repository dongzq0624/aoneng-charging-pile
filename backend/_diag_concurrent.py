"""并发：请求 + 实时日志"""
import requests, json, time, subprocess, sys

BASE = "http://127.0.0.1:8000"

# 登录
r = requests.post(f"{BASE}/api/auth/login", json={"username": "admin", "password": "123456"})
token = r.json()["data"]["token"]
headers = {"Authorization": f"Bearer {token}"}

# 并发：请求 + 看日志
import threading

def do_request():
    time.sleep(1)  # 等日志先打一会儿
    print("\n=== REQUEST START ===")
    t0 = time.time()
    try:
        r = requests.post(f"{BASE}/api/chat/stream",
                          json={"content": "一体式与分体式怎么选"},
                          headers=headers, stream=True, timeout=180)
        for line in r.iter_lines(decode_unicode=True):
            if line and ("retrieve" in line or "relevance" in line or "暂无此信息" in line or "ERROR" in line or "milvus" in line.lower() or "chunks" in line or "timeout" in line.lower()):
                print(f"  >> {line}")
    except Exception as e:
        print(f"  ERROR: {e}")
    print(f"=== REQUEST END ({time.time()-t0:.1f}s) ===")

threading.Thread(target=do_request, daemon=True).start()
time.sleep(200)
