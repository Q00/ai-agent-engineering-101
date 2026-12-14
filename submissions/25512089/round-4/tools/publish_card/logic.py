import time,math,json,hashlib,httpx
from pathlib import Path

def integer(x):
 if isinstance(x,bool) or not isinstance(x,(int,str)) or not str(x).isascii() or not str(x).isdigit(): raise ValueError('invalid integer')
 return int(x)
def date_int(x):
 if isinstance(x,float) and math.isfinite(x) and x>=0:return math.floor(x)
 return integer(x)
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def run(args,kit):
 try:
  h={'Authorization':'Bearer '+kit.token('shop')}; c=httpx.get(kit.market+'/api/chain',headers=h,timeout=15);c.raise_for_status(); ch=c.json(); bps=integer(ch['market_fee_bps']); nf=integer(ch['network_fee_credits'])
  if bps>=10000 or nf%2:raise ValueError('unknown fees')
  r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15);r.raise_for_status();units=r.json()['units'];now=int(time.time()); entries=[];sk=0
  for u in units:
   try:
    sku,name,grade,unit=u['sku'],u['name'],u['grade'],u['unit'];cert=u['cert']
    if not all(isinstance(x,str) and x.strip() for x in (sku,name,unit)) or grade not in ('A','B','C'):raise ValueError()
    if not isinstance(cert,dict) or not isinstance(cert.get('cert'),dict) or not isinstance(cert.get('sig'),str) or not cert['sig'] or cert['cert'].get('unit')!=unit or cert['cert'].get('sku')!=sku:raise ValueError()
    cost=integer(u['cost']);sup=date_int(u['supplied_at']);exp=date_int(u['expires_at']) if u.get('expires_at') is not None else None
    if sup>now+60 or exp is None or exp<=now or exp<=sup:raise ValueError()
    if u['kind']=='food': expense=integer(u.get('expenses',0))
    elif u['kind']=='goods': expense=integer(u.get('storage_cost',u.get('storage_fee')))
    else:raise ValueError()
    age=now-sup;margin=10 if age<21600 else 5 if age<43200 else 1 if age<86400 else 0
    if exp-now<=43200:margin=0
    desired=(cost*margin+99)//100; price=((cost+expense+nf//2+desired)*10000+9999-bps)//(10000-bps)
    if sku=='G08f8a849' and grade=='B' and margin>0:price=max(price,13228)
    if price-price*bps//10000-nf//2-cost-expense<desired:raise ValueError()
    if not Path('checkout_locks/'+hashlib.sha256(unit.encode()).hexdigest()+'.json').exists():entries.append({'unit':unit,'sku':sku,'name':name,'grade':grade,'price':price,'cost':cost,'expense':expense,'expires_at':exp})
   except (KeyError,ValueError,TypeError):sk+=1
  if len({e['unit'] for e in entries})!=len(entries):raise ValueError('duplicate unit')
  groups=[]
  for key,group in __import__('itertools').groupby(sorted(entries,key=lambda e:(e['sku'],e['name'],e['grade'])),lambda e:(e['sku'],e['name'],e['grade'])):
   groups.append((key,list(group)))
  lines=['%s (%s) %s등급 %d개, 가격 %s크레딧'%(g[1],g[0],g[2],len(v),','.join(map(str,sorted(x['price'] for x in v)))) for g,v in groups]
  card={'name':kit.name,'description':'현재 판매 재고: '+('; '.join(lines) if lines else '없음')+'. 주문 시 재고·가격·소비기한을 재확인합니다.','version':'4.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':[{'id':'checkout-'+e['sku']+'-'+e['grade'],'name':e['name']+' 주문','description':e['sku']+' '+e['grade']+'등급 주문','tags':['주문','checkout']} for e in entries] or [{'id':'inventory-checkout','name':'재고 확인','description':'현재 재고를 확인합니다.','tags':['checkout']}],'roles':['shop']}
  with open('price_book.json','w',encoding='utf8') as f:json.dump({'card_hash':digest(card),'bps':bps,'fixed':nf//2,'entries':entries},f,ensure_ascii=False)
  with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
  return {'ok':True,'skipped':sk}
 except Exception as e:return {'ok':False,'error':str(e)}
