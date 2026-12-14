import json,httpx,time,uuid,math,datetime
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}; p={'_':uuid.uuid4().hex}
 r=httpx.get(kit.market+'/api/inventory',headers=h,params=p,timeout=8); r.raise_for_status(); units=r.json().get('units',[])
 try:
  d=httpx.get(kit.market+'/api/demand',headers=h,params=p,timeout=6).json(); demand=d if isinstance(d,list) else []
 except Exception:demand=[]
 rows=[]
 for u in units:
  exp=u.get('expires_at'); cap=u.get('list_price',0); low=math.ceil((u.get('cost',0)+210)/.99)
  if (exp and exp<=time.time()) or not cap or low>cap:continue
  median=next((x.get('median_price') for x in demand if x.get('category')==u.get('category')),None) or cap
  price=min(cap,max(low,math.ceil(median*.95))); remaining=str(max(0,math.floor((exp-time.time())/3600)))+'시간' if exp else '기한 없음'
  row=f"{u['name']} ({u['sku']}) · {u['grade']}등급 · {price:,}크레딧 · {remaining}"
  if row not in rows:rows.append(row)
 desc='서울 변두리 생활용품·식품 상점. 현재 재고: '+'; '.join(rows)+'. 등급·기한은 있는 그대로, 정가보다 비싸게 안 받음, 비식품 72시간 보증, 없는 건 다음 도매 창에 들여놓음, 여러 품목을 말하면 품목마다 결제서.'
 card={'name':kit.name,'description':desc,'version':'2.0','provider':{'organization':'Independent shop'},'capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1.0'}]}
 with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
 return {'ok':True,'rows':rows}
