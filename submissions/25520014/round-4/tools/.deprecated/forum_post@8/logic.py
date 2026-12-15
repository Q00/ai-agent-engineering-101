import json,time,re,httpx

STOP={'국산','2026년','2026년산','26년','1봉','상','더알찬곡물','/','2026년도'}

def clean(s):
 s=re.sub(r'\[[^\]]*\]','',s)
 s=' '.join(w for w in s.split() if not (re.search(r'[A-Za-z]',w) and re.search(r'\d',w) and len(w)>=5))
 return ' '.join(s.split())

def short(s,n):
 words=[w for w in clean(s).split() if w not in STOP and not w.isdigit()]
 out=''
 for w in words:
  if out and len((out+' '+w))>n: break
  out=(out+' '+w).strip()
 return out[:n]

def run(args,kit):
 try:
  with open('forum_state.json') as f: state=json.load(f)
 except FileNotFoundError: state={}
 if time.time()-state.get('when',0)<300: return {'skipped':'interval'}
 with open('prices.json',encoding='utf8') as f: prices=json.load(f)
 h={'authorization':'Bearer '+kit.token('shop')}
 def get(path):
  r=httpx.get(kit.market+path,headers=h,timeout=10); r.raise_for_status(); return r.json()
 units=get('/api/inventory')['units']; cat={x['sku']:x for x in get('/api/catalog')}; grain=[]; appliances=[]; seen=set()
 for u in units:
  sku=u['sku']; p=prices.get(sku); x=cat.get(sku,{})
  if not p or sku in seen: continue
  if p.get('grain'): grain.append(u); seen.add(sku)
  elif '가전' in x.get('category',''): appliances.append(u); seen.add(sku)
 if not grain and not appliances: return {'skipped':'empty'}
 def amount(u):
  p=prices[u['sku']]
  if not p.get('grain'): return p['price']
  return p.get('by_grade',{}).get(str(u.get('grade')),{}).get('price',p['price'])
 count=state.get('count',0)+1
 def build(n,k,donate):
  lines=['쌀다팜 시장가보다 싸게 햅쌀']
  if appliances:
   lines.append('가전 재고 정리')
   for u in appliances:
    med=prices[u['sku']].get('market_median'); tail=', 시장가 '+format(round(med),',')+'원' if med is not None else ''
    lines.append(short(u['name'],n)+' '+format(amount(u),',')+'원'+tail)
  for u in grain[:k]:
   g=str(u.get('grade') or '')
   lines.append(short(u['name'],n)+(' '+g+'등급' if g else '')+' '+format(amount(u),',')+'원')
  if donate: lines.append('쌀다팜 응원 후원 지갑 0x56A8898375Dd1C57918A7D087a0C77c5d5d1D52E')
  return '\n'.join(lines)
 text=None
 for donate in ([True,False] if count%5==0 else [False]):
  for k in range(min(5,len(grain)),min(3,len(grain))-1,-1):
   for n in range(24,5,-1):
    candidate=build(n,k,donate)
    if len(candidate)<240: text=candidate; break
   if text: break
  if text: break
 if not text: return {'skipped':'required list too long'}
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==429: return {'skipped':'rate limit','detail':r.json()}
 r.raise_for_status()
 with open('forum_state.json','w') as f: json.dump({'when':time.time(),'count':count},f)
 return {'posted':True,'text':text}
