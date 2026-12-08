import httpx, json, os, re, time

DATA = 'data/lexicon.json'
SYN = {
 '계란': ['계란','난각','유정란','달걀'],
 '쌀': ['쌀','백미','현미','햅쌀','새청무'],
 '김치': ['김치','총각김치','알타리'],
 '취나물': ['취나물','나물'],
 '두부': ['두부'],
 '생수': ['생수','몽베스트'],
 '둥굴레': ['둥굴레','둥굴레차'],
 '고구마': ['고구마','고구마스틱'],
}
SZ = re.compile(r'(\d+(?:\.\d+)?)\s*(kg|g|구|개|입|팩|봉|T|ml|l)', re.I)

def norm(s):
 return re.sub(r'[\s\[\]()/·,]+', '', str(s or '')).lower()

def sizes(name):
 out = []
 for n, u in SZ.findall(str(name or '')):
  u = u.lower()
  v = float(n)
  if u == 'ml' or u == 'l': u = 'ml'; v = v*1000 if u=='l' else v
  out.append((v, u))
 return out

def rows(x):
 if isinstance(x, list): return x
 if isinstance(x, dict):
  for k in ('body','items','units','catalog'):
   if isinstance(x.get(k), list): return x[k]
   if isinstance(x.get(k), dict):
    r = rows(x[k])
    if r: return r
 return []

def run(args, kit):
 mode = str(args.get('mode') or 'resolve')
 if mode == 'build':
  with httpx.Client(timeout=20) as c:
   cat = rows(c.get(kit.market.rstrip('/') + '/api/catalog').json())
  lex = {}
  for it in cat:
   if not isinstance(it, dict): continue
   sku = str(it.get('sku') or '')
   name = str(it.get('name') or '')
   if not sku: continue
   lex[sku] = {'name': name, 'category': it.get('category'), 'list_price': it.get('list_price'), 'kind': it.get('kind'), 'sizes': sizes(name), 'norm': norm(name)}
  os.makedirs('data', exist_ok=True)
  json.dump({'built_at': int(time.time()), 'items': lex}, open(DATA, 'w', encoding='utf8'), ensure_ascii=False)
  return {'ok': True, 'count': len(lex)}
 q = str(args.get('query') or '')
 nq = norm(q)
 if not nq: return {'ok': False, 'error': 'no_query'}
 lex = {}
 try: lex = json.load(open(DATA, encoding='utf8')).get('items', {})
 except Exception: pass
 if not lex:
  return {'ok': False, 'error': 'empty_lexicon', 'hint': 'run with mode=build'}
 qs = sizes(q)
 cands = []
 for sku, it in lex.items():
  n = it.get('norm', '')
  sc = 0
  for key, al in SYN.items():
   if any(norm(a) in nq for a in al) and any(norm(a) in n for a in al):
    sc += 2
    break
  toks = [t for t in re.split(r'[^0-9a-zA-Z가-힣]+', q) if len(t) >= 2]
  hits = sum(1 for t in toks if norm(t) and norm(t) in n)
  sc += hits
  if qs:
   ok = all(any(abs(v - sv) < 1e-6 and u == su for sv, su in it.get('sizes', [])) for v, u in qs)
   if not ok: continue
   sc += 1
  if sc > 0:
   cands.append({'sku': sku, 'name': it.get('name'), 'score': sc, 'sizes': it.get('sizes'), 'list_price': it.get('list_price')})
 cands.sort(key=lambda z: -z['score'])
 lim = int(args.get('limit') or 5)
 top = cands[:lim]
 return {'ok': True, 'query': q, 'candidates': top, 'ambiguous': len(top) > 1, 'best': top[0] if top else None}
