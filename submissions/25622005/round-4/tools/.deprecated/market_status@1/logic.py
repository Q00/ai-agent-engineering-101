import json, os, time, httpx

def run(args,kit):
 p='market_status.json'
 try: s=json.load(open(p,encoding='utf8'))
 except: s={'seq':0}
 if args.get('reset'): s={'seq':0}
 rows=[]; after=s['seq']; h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=20) as c:
  for _ in range(20):
   r=c.get(kit.market+'/api/ledger',params={'after':after},headers=h)
   if r.status_code!=200: break
   d=r.json(); a=d if isinstance(d,list) else d.get('entries',d.get('ledger',[]))
   if not a: break
   rows+=a; n=max([x.get('seq',after) for x in a]);
   if n<=after: break
   after=n
  def get(u):
   try:
    r=c.get(kit.market+u,headers=h); return r.json() if r.status_code==200 else {}
   except: return {}
  extra={u:get(u) for u in ['/api/shops','/api/board','/api/village','/api/forum?limit=20']}
 s['seq']=after; s['rows']=(s.get('rows',[])+rows)[-5000:]
 json.dump(s,open(p,'w',encoding='utf8'),ensure_ascii=False)
 now=time.time(); g={}; mine=0; broken=0
 for x in s['rows']:
  if x.get('type')=='broken': broken+=1
  if x.get('type')!='settle': continue
  t=x.get('timestamp',now)
  if isinstance(t,(int,float)) and t>=now-3600:
   k=(x.get('sku','?'),x.get('grade','?')); g.setdefault(k,[]).append(x.get('price',0))
   if x.get('shop')==kit.address('shop') or x.get('seller')==kit.address('shop'): mine+=1
 stats='; '.join(f'{k[0]}/{k[1]} {len(v)}건 {min(v)}-{max(v)}' for k,v in g.items()) or '최근 판매 없음'
 return json.dumps({'settles':stats,'my_settle':mine,'my_broken':broken,**extra},ensure_ascii=False)[:1450]