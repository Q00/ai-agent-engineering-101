import json, math, time, httpx
FRESH = '채소 야채 나물 계란 곡물 생수 김치 과일 생선 두부'.split()
def min_price(u, n):
 c = u.get('cost') or 0
 h = ((u.get('expires_at') or 9e12) - n) / 3600
 if h <= 6:
  return max(300, math.ceil(c * .3))
 if h <= 24:
  return max(300, math.ceil(c * .6))
 return math.ceil((c * 1.1 + 210) / .99)
def run(a, k):
 q = (a.get('query') or '').split()
 try:
  res = json.load(open('test_state.json' if k.testing else 'handler_state.json', encoding='utf-8'))['reserved']
 except:
  res = {}
 if k.testing and '_inventory' in a:
  us = a['_inventory']
 else:
  hd = {'authorization': 'Bearer ' + k.token('shop')}
  us = httpx.get(k.market + '/api/inventory', headers=hd, timeout=15).json()['units']
 n = time.time()
 hot, rows, top = {}, {}, {}
 for u in us:
  h = ((u.get('expires_at') or 9e12) - n) / 3600
  if h <= 0 or res.get(u.get('unit'), {}).get('until', 0) > n:
   continue
  nm = u.get('name') or ''
  t = nm + str(u.get('category'))
  if q and not any(w in t for w in q):
   continue
  ky = (u.get('sku'), nm[:30], u.get('grade') or '?')
  if h <= 24:
   g = hot.get(ky, [0, h, 9e9])
   hot[ky] = [g[0] + 1, min(g[1], h), min(g[2], min_price(u, n))]
   continue
  top[ky[0]] = max(top.get(ky[0], 0), u.get('cost') or 0)
  g = rows.setdefault(ky, [0, u.get('list_price') or 0, any(w in t for w in FRESH)])
  g[0] += 1
 out = ['[임박] sku|name|grade|count|hours|price']
 out += [f'{s}|{nm}|{gr}|{g[0]}|{g[1]:.1f}|{g[2]}' for (s, nm, gr), g in hot.items()]
 out.append('[일반] sku|name|grade|count|floor|list|price')
 for (s, nm, gr), g in rows.items():
  fl = math.ceil((top[s] * 1.1 + 210) / .99)
  p = {'A': g[1] * .8, 'B': g[1] * .75}.get(gr, fl) if g[2] else fl * 1.05
  out.append(f'{s}|{nm}|{gr}|{g[0]}|{fl}|{g[1]}|{max(fl, round(p))}')
 return {'stock': '\n'.join(out)[:4000]}
