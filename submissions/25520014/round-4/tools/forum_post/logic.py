import json,time,datetime,httpx

def stamp(v):
 try: return float(v)
 except (TypeError,ValueError):
  try: return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
  except Exception: return 0

def short(s):
 for term,label in [('새청무','새청무 5kg'),('씻어나온','씻은쌀 5kg'),('소포장','백미 2kg'),('현미','현미'),('귀리','귀리'),('보리','보리'),('건조기','건조기'),('냉장고','냉장고'),('밥솥','밥솥'),('수납장','수납장')]:
  if term in s: return label
 return s[:8]

def run(args,kit):
 try:
  with open('forum_state.json') as f: state=json.load(f)
 except FileNotFoundError: state={}
 if time.time()-state.get('when',0)<300: return {'skipped':'interval'}
 with open('prices.json',encoding='utf8') as f: prices=json.load(f)
 h={'authorization':'Bearer '+kit.token('shop')}
 def get(p):
  r=httpx.get(kit.market+p,headers=h,timeout=10); r.raise_for_status(); return r.json()
 units=get('/api/inventory')['units']; cat={x['sku']:x for x in get('/api/catalog')}
 grains={}; apps={}; recent=[]
 def price(u):
  p=prices[u['sku']]; return p.get('by_grade',{}).get(str(u.get('grade')),{}).get('price',p['price']) if p.get('grain') else p['price']
 for u in units:
  sku=u['sku']; p=prices.get(sku)
  if not p: continue
  if p.get('grain'):
   key=(sku,str(u.get('grade') or '')); grains.setdefault(key,u)
   name=u.get('name',''); t=stamp(u.get('supplied_at'))
   if ('쌀' in name or '백미' in name or '현미' in name or '찹쌀' in name) and t and 0<=time.time()-t<86400: recent.append(u)
  elif cat.get(sku,{}).get('kind')=='goods' or any(w in cat.get(sku,{}).get('category','') for w in ('가전','가구')): apps.setdefault(sku,u)
 if not grains and not apps: return {'skipped':'empty'}
 recent.sort(key=lambda u:('ABC'.find(str(u.get('grade'))) if str(u.get('grade')) in 'ABC' else 3,-stamp(u.get('supplied_at'))))
 new=recent[0] if recent else None; nk=(new['sku'],str(new.get('grade') or '')) if new else None
 keys=sorted((k for k in grains if k!=nk),key=lambda k:({'A':0,'B':1,'C':2}.get(k[1],3),k[0]))
 count=state.get('count',0)+1
 lines=[]
 if apps:
  names=list(dict.fromkeys(short(u['name']) for u in apps.values())); ps=[price(u) for u in apps.values()]
  lines.append('·'.join(names)+' '+format(min(ps),',')+'원'+('부터' if max(ps)>min(ps) else '')+' 원가 판매 (쌀다팜)')
 lines.append('시장가보다 싸게 쌀다팜')
 def grain(u): return short(u['name'])+' '+str(u.get('grade') or '')+'등급 '+format(price(u),',')+'원'
 if new: lines.append('오늘 들어온 쌀: '+grain(new))
 fixed=lines[:]; entries=[(k,grain(grains[k])) for k in keys]
 donation='쌀다팜 응원 후원 지갑 0x56A8898375Dd1C57918A7D087a0C77c5d5d1D52E' if count%5==0 else None
 def text(): return '\n'.join(fixed+[v for _,v in entries]+([donation] if donation else []))
 while len(text())>=240 and entries:
  i=next((i for i in range(len(entries)-1,-1,-1) if entries[i][0][1]=='C'),len(entries)-1); entries.pop(i)
 if len(text())>=240 and donation: donation=None
 if len(text())>=240: return {'skipped':'required list too long'}
 body=text()
 if args.get('dry_run'): return {'text':body,'dry_run':True}
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':body},timeout=10)
 if r.status_code==429: return {'skipped':'rate limit'}
 r.raise_for_status()
 with open('forum_state.json','w') as f: json.dump({'when':time.time(),'count':count},f)
 return {'posted':True,'text':body}
