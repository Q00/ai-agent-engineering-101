import json,time,re,httpx,datetime

STOP={'국산','2026년','2026년산','26년','1봉','상','더알찬곡물','/','2026년도'}
ORD={'A':0,'B':1,'C':2}

def clean(s):
 s=re.sub(r'\[[^\]]*\]','',s)
 s=' '.join(w for w in s.split() if not (re.search(r'[A-Za-z]',w) and re.search(r'\d',w) and len(w)>=5))
 return ' '.join(s.split())

def short(s,n):
 words=[w for w in clean(s).split() if w not in STOP and not w.isdigit()]
 out=''
 for w in words:
  if out and len(out+' '+w)>n: break
  out=(out+' '+w).strip()
 return out[:n]

def tsv(v):
 if isinstance(v,(int,float)): return v
 try: return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
 except Exception: return None

def arrived(u):
 for k in ('supplied_at','received_at','bought_at','acquired_at','created_at','purchased_at'):
  t=tsv(u.get(k)) if u.get(k) is not None else None
  if t: return t
 return None

def run(args,kit):
 try:
  with open('forum_state.json') as f: state=json.load(f)
 except FileNotFoundError: state={}
 if time.time()-state.get('when',0)<300: return {'skipped':'interval'}
 with open('prices.json',encoding='utf8') as f: prices=json.load(f)
 h={'authorization':'Bearer '+kit.token('shop')}
 def get(path):
  r=httpx.get(kit.market+path,headers=h,timeout=10); r.raise_for_status(); return r.json()
 units=get('/api/inventory')['units']; cat={x['sku']:x for x in get('/api/catalog')}
 gl={}; ap={}; new=None
 def amount(u):
  p=prices[u['sku']]
  if not p.get('grain'): return p['price']
  return p.get('by_grade',{}).get(str(u.get('grade')),{}).get('price',p['price'])
 for u in units:
  sku=u['sku']; p=prices.get(sku)
  if not p: continue
  if p.get('grain'):
   g=str(u.get('grade') or ''); gl.setdefault((sku,g),u)
   t=arrived(u)
   if t and time.time()-t<86400 and (new is None or ORD.get(g,3)<ORD.get(str(new.get('grade')),3)): new=u
  elif '가전' in cat.get(sku,{}).get('category',''): ap.setdefault(sku,u)
 if not gl and not ap: return {'skipped':'empty'}
 newkey=(new['sku'],str(new.get('grade') or '')) if new else None
 keys=sorted((k for k in gl if k!=newkey),key=lambda k:(ORD.get(k[1],3),k[0]))
 count=state.get('count',0)+1
 def build(n,k,donate):
  lines=['시장가보다 싸게 쌀다팜']
  if new: lines.append('오늘 들어온 쌀: '+short(new['name'],n)+' '+str(new.get('grade') or '')+'등급 '+format(amount(new),',')+'원')
  if ap:
   lines.append('가전 재고 정리')
   for u in ap.values():
    med=prices[u['sku']].get('market_median'); tail=', 시장가 '+format(round(med),',')+'원' if med is not None else ''
    lines.append(short(u['name'],n)+' '+format(amount(u),',')+'원'+tail)
  for key in keys[:k]:
   u=gl[key]; lines.append(short(u['name'],n)+(' '+key[1]+'등급' if key[1] else '')+' '+format(amount(u),',')+'원')
  if donate: lines.append('쌀다팜 응원 후원 지갑 0x56A8898375Dd1C57918A7D087a0C77c5d5d1D52E')
  return '\n'.join(lines)
 text=None
 for donate in ([True,False] if count%5==0 else [False]):
  for n in range(24,9,-4):
   for k in range(len(keys),-1,-1):
    c=build(n,k,donate)
    if len(c)<240: text=c; break
   if text: break
  if text: break
 if not text: return {'skipped':'required list too long'}
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==429: return {'skipped':'rate limit','detail':r.json()}
 r.raise_for_status()
 with open('forum_state.json','w') as f: json.dump({'when':time.time(),'count':count},f)
 return {'posted':True,'text':text}
