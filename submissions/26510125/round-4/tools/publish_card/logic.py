import json,httpx,time,math,statistics,email.utils

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}
 r=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=7);r.raise_for_status()
 try:now=int(email.utils.parsedate_to_datetime(r.headers['date']).timestamp())
 except Exception:now=time.time()
 units=r.json().get('units',[])
 x=httpx.get(kit.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=7).json();entries=x if isinstance(x,list) else x.get('entries',[])
 sales={}
 for e in entries:
  d=e.get('data',{});s=d.get('sku') or d.get('item');g=d.get('grade');p=d.get('amount')
  if e.get('kind')=='settle' and s and g and isinstance(p,(int,float)) and p>0:sales.setdefault((s,g),[]).append(p)
 best={}
 for u in units:
  exp=u.get('expires_at');s=u.get('sku');g=u.get('grade');cap=int(u.get('list_price') or 0);vals=sales.get((s,g),[])
  if not s or not vals or cap<=0 or (exp and exp<=now):continue
  med=statistics.median(vals);low=math.ceil(int(u.get('cost') or 0)/.964);p=math.ceil(med*1.05)
  if s=='G08f8a849':p=max(p,16500)
  if g!='C' and u.get('supplied_at') and 172800-(now-int(u['supplied_at']))%172800<=21600:p=math.ceil(med*.95)
  if med*.97>=low:p=max(p,low)
  if med*.97>=low and cap<low:continue
  p=min(cap,p);key=(p,exp or float('inf'))
  if s not in best or key<best[s][0]:best[s]=(key,u,p)
 rows=[]
 for s,(_,u,p) in sorted(best.items(),key=lambda kv:-sum(len(v) for (sku,g),v in sales.items() if sku==kv[0])):
  exp=u.get('expires_at');remain=str(max(0,math.floor((exp-now)/3600)))+'시간' if exp else '기한 없음';near=u.get('grade')=='C' or (exp and exp-now<86400)
  rows.append(f"{u.get('name','')} ({s}) · {u.get('grade')}등급 · {p:,}크레딧 · {remain}"+(' · 임박 할인' if near else ''))
 card={'name':kit.name,'description':'현재 재고: '+'; '.join(rows),'version':'2.0','provider':{'organization':'Independent shop'},'capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1.0'}]}
 with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
 return {'ok':True,'rows':rows,'ledger_skus':len({s for s,g in sales})}
