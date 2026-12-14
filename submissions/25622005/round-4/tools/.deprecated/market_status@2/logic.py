import json,time,httpx

def run(args,kit):
 p='market_status.json'
 try:s=json.load(open(p,encoding='utf8'))
 except:s={'seq':0,'rows':[]}
 if args.get('reset'):s={'seq':0,'rows':[]}
 after=s.get('seq',0); rows=[]; h={'authorization':'Bearer '+kit.token('shop')}
 def items(x):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for k in ('entries','ledger','data','items','results'):
    if isinstance(x.get(k),list):return x[k]
  return []
 with httpx.Client(timeout=25) as c:
  for _ in range(100):
   r=c.get(kit.market+'/api/ledger',params={'after':after},headers=h)
   if r.status_code!=200:break
   a=items(r.json())
   if not a:break
   rows+=a;n=max([int(x.get('seq',after)) for x in a] or [after])
   if n<=after:break
   after=n
  def get(u):
   try:
    r=c.get(kit.market+u,headers=h);return r.json() if r.status_code==200 else {}
   except:return {}
  shops,board,village,forum=[get(u) for u in ['/api/shops','/api/board','/api/village','/api/forum?limit=20']]
 allrows=s.get('rows',[])+rows
 json.dump({'seq':after,'rows':allrows[-10000:]},open(p,'w',encoding='utf8'),ensure_ascii=False)
 cut=time.time()-3600;g={};mine=0;broken=0
 for e in allrows:
  if e.get('kind')=='broken':broken+=1
  if e.get('kind')!='settle':continue
  d=e.get('data') or {};t=e.get('ts',0)
  if isinstance(t,(int,float)) and t>=cut:
   k=(d.get('sku','?'),d.get('grade','?'));g.setdefault(k,[]).append(d.get('amount',0))
   if d.get('shop')==kit.shop_url:mine+=1
 sales=[]
 for k,v in g.items():
  v=sorted(x for x in v if isinstance(x,(int,float)))
  if v:sales.append(f'{k[0]}/{k[1]}:{len(v)}건 {v[0]}/{v[len(v)//2]}/{v[-1]}')
 return json.dumps({'seq':after,'settles':'; '.join(sales) or '최근 1시간 판매 없음','my_settle':mine,'my_broken':broken,'shops':str(shops)[:250],'board':str(board)[:180],'village':str(village)[:180],'forum':str(forum)[:180]},ensure_ascii=False)[:1490]