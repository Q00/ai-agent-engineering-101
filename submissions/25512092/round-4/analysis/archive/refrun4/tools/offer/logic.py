import json
import math
import time
import httpx

def min_price(u, now):
 c = float(u.get('cost') or 0)
 h = (float(u.get('expires_at') or 9e12) - now) / 3600
 if h <= 6:
  return max(300, math.ceil(c * 0.3))
 if h <= 24:
  return max(300, math.ceil(c * 0.6))
 return math.ceil((c * 1.1 + 210) / 0.99)

def run(a, k):
 key = str(a.get('customer_key') or '').strip()
 sku = str(a.get('sku') or '').strip()
 price = int(a.get('price') or 0)
 if not key or not sku or price <= 0:
  return {'ok': False, 'error': 'customer_key, sku, price are required'}
 path = 'test_state.json' if k.testing else 'handler_state.json'
 try:
  st = json.load(open(path, encoding='utf-8'))
 except Exception:
  st = {}
 if not isinstance(st, dict):
  st = {}
 res = st.get('reserved')
 if not isinstance(res, dict):
  res = {}
 if k.testing and '_inventory' in a:
  units = a['_inventory']
 else:
  head = {'authorization': 'Bearer ' + k.token('shop')}
  units = httpx.get(k.market + '/api/inventory', headers=head, timeout=15).json()['units']
 now = time.time()
 lows = []
 for u in units:
  r = res.get(u.get('unit'))
  if u.get('sku') != sku or u.get('cost') is None:
   continue
  if isinstance(r, dict) and r.get('until', 0) > now:
   continue
  if float(u.get('expires_at') or 9e12) <= now:
   continue
  lows.append((min_price(u, now), u.get('unit')))
 if not lows:
  return {'ok': False, 'error': 'no free unit of this sku'}
 floor, unit = min(lows)
 if price < floor:
  return {'ok': False, 'floor': floor}
 if not isinstance(st.get('offers'), dict):
  st['offers'] = {}
 st['offers'][key] = {'sku': sku, 'price': price, 'ts': int(now), 'unit': unit}
 with open(path, 'w', encoding='utf-8') as f:
  json.dump(st, f, ensure_ascii=False)
 return {'ok': True, 'unit': unit, 'price': price, 'floor': floor}
