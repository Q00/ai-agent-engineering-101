import httpx,json,math

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=15) as c:
  r=c.get(kit.market+'/api/inventory',headers=h);r.raise_for_status();units=r.json().get('units',[])
  r=c.get(kit.market+'/api/restock');r.raise_for_status();rest=r.json();now=int(rest['now'])
 try:
  with open('policy.json',encoding='utf-8') as f:pol=json.load(f)
 except (OSError,ValueError):pol={}
 agg={}
 for u in units:
  sku=str(u.get('sku'));g=str(u.get('grade','A')).upper();cost=int(u.get('cost',0) or 0)
  try:hours=max(0,(float(u['expires_at'])-now)/3600)
  except (TypeError,ValueError,KeyError):hours=None
  factor=.90 if hours is not None and hours<=24 else .95 if hours is not None and hours<=48 else 1
  try:p=int(pol.get(sku,u.get('list_price',0)))
  except (ValueError,TypeError):p=0
  p=max(math.ceil((cost+210)*1.1/.99),int(p*{'B':.95,'C':.85}.get(g,1)*factor))
  key=(sku,u.get('name',sku),g,p);agg[key]=agg.get(key,0)+1
 stock=[{'sku':s,'name':n,'grade':g,'price':p,'qty':q} for (s,n,g,p),q in agg.items()]
 lines=['%s %s등급 %d원 %d개'%(x['name'],x['grade'],x['price'],x['qty']) for x in stock]
 desc='마을곳간. 품목명을 메시지로 보내면 품목별 결제서와 10분 예약을 드립니다. 보증 48시간. 세제·치약·티슈 없음. 현재 재고: '+ '; '.join(lines)
 card={'name':kit.name,'description':desc,'stock_now':stock,'next_supply_opens_at':rest.get('opens_at'),'updated':now,'how_to_buy':'품목명을 메시지로 보내 주세요. 결제서는 품목마다 하나, 예약은 10분입니다.'}
 with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return {'written':True,'skus':len(set(x['sku'] for x in stock)),'units':len(units)}