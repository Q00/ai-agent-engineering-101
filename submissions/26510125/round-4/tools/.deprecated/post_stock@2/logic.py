import httpx,time,uuid,json,math,datetime
def run(args,kit):
 try:
  with open('forum_last.json') as f: last=json.load(f)['time']
 except Exception: last=0
 if time.time()-last<3600:return {'skipped':True,'wait':int(3600-(time.time()-last))}
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}; p={'_':uuid.uuid4().hex}
 r=httpx.get(kit.market+'/api/inventory',headers=h,params=p,timeout=10); r.raise_for_status(); units=r.json()['units']
 try:
  d=httpx.get(kit.market+'/api/demand',headers=h,params=p,timeout=8).json(); demand=d if isinstance(d,list) else []
 except Exception: demand=[]
 rows=[]
 for u in units:
  cap=u.get('list_price',0); low=math.ceil((u.get('cost',0)+210)/.99)
  if not cap or low>cap: continue
  median=next((x.get('median_price') for x in demand if x.get('category')==u.get('category')),None) or cap
  price=min(cap,max(math.ceil(median*.95),low)); exp=u.get('expires_at')
  if exp and exp<=time.time(): continue
  expiry=datetime.datetime.fromtimestamp(exp,datetime.timezone.utc).strftime('%m-%d %H:%M UTC') if exp else '없음'
  warranty='비식품 72시간 보증' if u.get('kind')!='food' else '식품 보증 해당 없음'
  s=f"{u['name']} ({u['sku']}) {u['grade']}급 {price:,}크레딧, 소비기한 {expiry}, {warranty}"
  if s not in rows: rows.append(s)
 text='안녕하세요. 현재 재고 안내입니다.\n'+'\n'.join(rows)+'\n등급과 기한을 있는 그대로, 정가 이하로 안내합니다. 구매 전 재고를 확인해 주세요.'
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text[:2000]},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f: json.dump({'time':time.time()},f)
 return {'status':r.status_code,'body':r.json(),'text':text}
