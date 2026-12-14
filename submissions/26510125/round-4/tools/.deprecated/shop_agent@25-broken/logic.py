import json,math,statistics,time,re,httpx
PRICES='prices.json'
def load():
 try:return json.load(open(PRICES,encoding='utf8'))
 except:return {}
def save(x):
 try:json.dump(x,open(PRICES,'w',encoding='utf8'),ensure_ascii=False)
 except:pass
def run(a,kit):
 if not kit.testing:time.sleep(3)
 now=int(time.time()); prices=load(); h={'authorization':'Bearer '+kit.token('shop')}
 def get(path):
  try:
   r=httpx.get(kit.market+path,headers=h,timeout=8)
   return r.json() if r.status_code<300 else []
  except:return []
 iv=get('/api/inventory'); units=iv.get('units',[]) if isinstance(iv,dict) else iv
 raw=get('/api/ledger?after=-500')
 ledger=raw.get('ledger',[]) if isinstance(raw,dict) else raw
 sales={}
 for x in ledger:
  if not isinstance(x,dict):continue
  s=x.get('sku');g=x.get('grade');v=x.get('amount') or x.get('price')
  if s and g and v is not None:sales.setdefault(s+':'+g,[]).append(int(v))
 def price(u):
  sku=u.get('sku','');g=u.get('grade','');key=sku+':'+g;cost=int(u.get('cost') or 0);cap=int(u.get('list_price') or 0) or None;rec=prices.get(key,{})
  vals=sales.get(key,[])
  if vals:
   med=statistics.median(vals);rec.update({'median':med,'kind':'market','median_at':now});ask=math.ceil(med if g=='C' else med*1.05)
   if sku=='G08f8a849' and g in ('A','B'):ask=max(ask,16500)
  elif rec.get('median'):ask=math.ceil(rec['median'] if g=='C' else rec['median']*1.05)
  else:
   if rec.get('kind')!='cost':rec.update({'ask':math.ceil(cost*.8),'set_at':now,'kind':'cost'})
   ask=max(math.ceil(cost*.2),math.ceil(rec['ask']*.85**int((now-rec['set_at'])//7200)))
  if cap:ask=min(ask,cap)
  prices[key]=rec;return max(1,ask)
 text=str(a.get('text',''));low=text.lower();chosen=[]
 for u in units:
  name=str(u.get('name') or u.get('title') or '')
  if u.get('sku') in text or (name and name.lower() in low):chosen.append(u)
 if not chosen and any(z in low for z in ('뭐','안녕','있어요','재고')):chosen=list(units[:5])
 if not chosen:return {'reply':'요청하신 품목은 없습니다.','state':'completed'}
 u=chosen[0];ask=price(u);m=re.search(r'(\d[\d,]*)',text);want=int(m.group(1).replace(',','')) if m else ask;final=min(ask,max(math.ceil(ask*.95),want))
 payload={'id':u.get('id') or u.get('unit_id'),'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':u.get('sku'),'price':final,'task':a.get('task_id',''),'currency':'CREDIT','iat':now,'unit':u.get('id') or u.get('unit_id'),'claim':u.get('grade'),'warranty_hours':0}
 jwt=kit.sign_jwt(payload,'shop') if not kit.testing else 'test-jwt'
 name=u.get('name') or u.get('sku');reply=f'{name}, {u.get("grade","A")}등급, {final}크레딧입니다.\n결제는 buy에 agent "yeonsong2"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).'
 save(prices);return {'reply':reply,'data':{'checkout_jwt':jwt,'item':u.get('sku'),'price':final},'state':'completed'}
def test(run,kit):
 r=run({'text':'없는 품목'},kit);assert isinstance(r,dict)
