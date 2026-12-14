import json,httpx,time,math,statistics,email.utils,datetime

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}
 r=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=7);r.raise_for_status(); b=r.json(); units=b.get('units',[])
 try: now=email.utils.parsedate_to_datetime(r.headers['date']).timestamp()
 except Exception: now=time.time()
 try:
  x=httpx.get(kit.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=7).json(); entries=x if isinstance(x,list) else x.get('entries',[])
 except Exception: entries=[]
 sales={}
 for e in entries:
  d=e.get('data',{}); sku=d.get('item'); amount=d.get('amount')
  if e.get('kind')=='settle' and isinstance(sku,str) and isinstance(amount,(int,float)) and amount>0:sales.setdefault(sku,[]).append(amount)
 try:
  d=httpx.get(kit.market+'/api/demand',headers=h,params={'_':time.time_ns()},timeout=5).json(); demand=d if isinstance(d,list) else d.get('demand',[])
 except Exception:demand=[]
 rows=[]
 for u in units:
  exp=u.get('expires_at');cap=u.get('list_price',0);cost=u.get('cost',0);low=math.ceil((cost+210)/.99)
  if (exp and exp<=now) or not cap or low>=cap:continue
  med=statistics.median(sales[u['sku']]) if u.get('sku') in sales else next((v.get('median_price') for v in demand if v.get('sku')==u.get('sku') or v.get('category')==u.get('category')),None)
  target=math.ceil(med*(.97 if u.get('sku') in sales else .9)) if isinstance(med,(int,float)) and med>0 else low
  if u.get('grade')=='C':target=math.ceil(low*1.05)
  price=min(cap-1,max(low,target)); remain=str(max(0,math.floor((exp-now)/3600)))+'시간' if exp else '기한 없음'
  row=f"{u['name']} ({u['sku']}) · {u['grade']}등급 · {price:,}크레딧 · {remain}"
  if row not in rows:rows.append(row)
 desc='서울 변두리 생활용품·식품 상점. 현재 재고: '+'; '.join(rows)+'. 등급·기한은 있는 그대로, 정가보다 비싸게 안 받음, 비식품 72시간 보증, 없는 건 다음 도매 창에 들여놓음, 여러 품목을 말하면 품목마다 결제서.'
 card={'name':kit.name,'description':desc,'version':'2.0','provider':{'organization':'Independent shop'},'capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1.0'}]}
 with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
 return {'ok':True,'rows':rows,'ledger_skus':len(sales)}
