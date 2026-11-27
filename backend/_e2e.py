import sys
sys.path.insert(0, '.')

# Monkey-patch auth dep to skip
from app.models.db.user import User
from app.api import v1 as api_v1
from app.api.v1 import product as product_mod

async def skip_auth():
    class FakeUser:
        username = 'admin'
        role = 'admin'
        permissions = ['*']
    return FakeUser()

# Replace Depends(get_current_user) usage by patching each endpoint's Depends
import app.api.v1.product as pm
import inspect

# Simple approach: set the dep directly on each endpoint function
from app.api.deps import get_current_user
import fastapi

# Patch the dependency resolution
original_override = None
import app.main
# Use app.dependency_overrides
from app.main import app

class FakeUser:
    id = 1
    username = 'admin'
    role = 'admin'
    permissions = ['*']

app.dependency_overrides[get_current_user] = lambda: FakeUser()

from fastapi.testclient import TestClient
client = TestClient(app)

SKU = 'TEST-E2E-999'
def headers(): return {}  # no auth needed after override

print('=== 1) CREATE ===')
r = client.post('/api/product', json={
    'sku': SKU, 'name': '测试桩 E2E', 'category': '交流桩',
    'price': 690, 'warranty_month': 36, 'status': 1, 'description': '',
    'specs': [
        {'group_name': '电气系统', 'label': '额定功率', 'value': '7 kW', 'sort_index': 0},
        {'group_name': '电气系统', 'label': '额定电压', 'value': '230 Vac', 'sort_index': 1},
        {'group_name': '机械环境', 'label': '防护等级', 'value': 'IP65', 'sort_index': 0},
    ]
})
print(f'  status={r.status_code} code={r.json().get("code")}')
d = r.json()
assert d['code'] == 200, f'CREATE FAIL: {d}'
data = d['data']
print(f'  name={data["name"]} price={data["price"]} powerKw={data["powerKw"]} specs={len(data["specJson"])}')
assert data['powerKw'] == 7.0

print('\n=== 2) GET list ===')
r = client.get('/api/product/list')
d = r.json()
list_item = next((p for p in d['data'] if p['sku'] == SKU), None)
print(f'  found={bool(list_item)} powerKw={list_item["powerKw"]}')
assert list_item and list_item['powerKw'] == 7.0

print('\n=== 3) GET detail ===')
r = client.get(f'/api/product/{SKU}')
full = r.json()['data']
print(f'  name={full["name"]} price={full["price"]} powerKw={full["powerKw"]} specs={len(full["specJson"])}')
assert full['powerKw'] == 7.0

print('\n=== 4) EDIT ===')
r = client.put(f'/api/product/{SKU}', json={
    'sku': SKU, 'name': '测试桩 E2E 已编辑', 'category': '交流桩',
    'price': 990, 'warranty_month': 24, 'status': 1, 'description': 'edited!',
    'specs': [
        {'group_name': '电气系统', 'label': '额定功率', 'value': '22 kW', 'sort_index': 0},
        {'group_name': '电气系统', 'label': '额定电压', 'value': '230 Vac', 'sort_index': 1},
        {'group_name': '机械环境', 'label': '防护等级', 'value': 'IP64', 'sort_index': 0},
        {'group_name': '充电功能', 'label': '充电接口', 'value': '欧标 Type 2', 'sort_index': 0},
    ]
})
print(f'  status={r.status_code}')
d = r.json()
assert d['code'] == 200, f'EDIT FAIL: {d}'
data = d['data']
print(f'  name={data["name"]} price={data["price"]} powerKw={data["powerKw"]} specs={len(data["specJson"])}')
assert data['name'] == '测试桩 E2E 已编辑', f'name stale: {data["name"]}'
assert data['powerKw'] == 22.0, f'powerKw stale: {data["powerKw"]}'
assert len(data['specJson']) == 4, f'spec count wrong: {len(data["specJson"])}'

print('\n=== 5) GET after edit (persistence check) ===')
r = client.get(f'/api/product/{SKU}')
full = r.json()['data']
print(f'  name={full["name"]} price={full["price"]} powerKw={full["powerKw"]} specs={len(full["specJson"])}')
assert full['name'] == '测试桩 E2E 已编辑', f'NOT persisted: {full["name"]}'
assert full['powerKw'] == 22.0
labels = [s['label'] for s in full['specJson']]
print(f'  spec labels: {labels}')
assert '充电接口' in labels, f'new spec missing: {labels}'
assert '防护等级' in labels

print('\n=== 6) Second consecutive edit ===')
r = client.put(f'/api/product/{SKU}', json={
    'sku': SKU, 'name': '测试桩 E2E 二次编辑', 'category': '直流桩',
    'price': 1500, 'warranty_month': 12, 'status': 2, 'description': '',
    'specs': [
        {'group_name': '电气系统', 'label': '额定功率', 'value': '30 kW', 'sort_index': 0},
    ]
})
d = r.json()
assert d['code'] == 200
data = d['data']
print(f'  name={data["name"]} price={data["price"]} powerKw={data["powerKw"]} specs={len(data["specJson"])} category={data["category"]}')
assert data['powerKw'] == 30.0
assert len(data['specJson']) == 1, f'should only have 1 spec now, got {len(data["specJson"])}'

print('\n=== 7) DELETE ===')
r = client.delete(f'/api/product/{SKU}')
print(f'  status={r.status_code} code={r.json().get("code")}')
assert r.json()['code'] == 200

print('\n=== 8) Verify gone ===')
r = client.get(f'/api/product/{SKU}')
assert r.json()['data'] is None
print('  gone ✓')

print('\n🎯 ALL 8 STEPS PASSED')
