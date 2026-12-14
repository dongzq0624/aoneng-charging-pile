$login = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/auth/login" `
    -Method POST -ContentType "application/json" `
    -Body '{"username":"admin","password":"123456"}' -TimeoutSec 10
$token = $login.data.token
$headers = @{ Authorization = "Bearer $token" }

# 直接用 Python 查 SQLite 数据库
$backendDir = "c:\Users\Administrator.DESKTOP-VH55UL7\Desktop\aoneng\aoneng-charging-pile\backend"
$dbPath = "$backendDir\aoneng_agent_checkpoint.db"

uv run python -c "
import sqlite3, json
conn = sqlite3.connect(r'$dbPath')
conn.row_factory = sqlite3.Row
cur = conn.execute('SELECT id, total_queries, status, created_at, result_json FROM rag_eval_results ORDER BY id DESC LIMIT 5')
for row in cur:
    data = json.loads(row['result_json']) if row['result_json'] else {}
    meta = data.get('metadata', {}) if isinstance(data, dict) else {}
    params = meta.get('parameters', {}) if isinstance(meta, dict) else {}
    started = meta.get('started_at', '-')
    finished = meta.get('finished_at', '-')
    print(f'#{row[\"id\"]}  type={data.get(\"evaluation_type\",\"?\")}  total={row[\"total_queries\"]}  created={row[\"created_at\"]}')
    print(f'  parameters: {params}')
    print(f'  started:  {started}')
    print(f'  finished: {finished}')
    if started and finished:
        # 计算耗时
        from datetime import datetime
        s = datetime.fromisoformat(started.replace(\"Z\", \"+00:00\"))
        f = datetime.fromisoformat(finished.replace(\"Z\", \"+00:00\"))
        mins = (f - s).total_seconds() / 60
        print(f'  duration: {mins:.1f} min')
    print()
conn.close()
"
