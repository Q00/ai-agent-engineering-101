import httpx,time,uuid,json,os,math,datetime
def run(args,kit):
 try:
  with open('forum_last.json') as f: last=json.load(f)['time']
 except Exception: last=0
 if time.time()-last<3600:return {'skipped':True,'wait':int(3600-(time.time()-last))}
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}; p={'_':uuid.uuid4().hex}
 inv=httpx.get(kit.market+'/api/inventory',headers=h,params=p,timeout=10); inv.raise_for_status(); units=inv.json()['units']
 d=httpx.get(kit.market+'/api/demand',headers=h,params=p,timeout=10); d.raise_for_status(); demand=d.json()
 rows=[]
 for u in units:
  median=next((x.get('median_price') for x in demand if x.get('category')==u.get('category')),None) or u.get('list_price') or 0
  price=max(math.ceil(median*.95),math.ceil((u.get('cost',0)+210)/.99)); exp=u.get('expires_at'); expiry=datetime.datetime.fromtimestamp(exp,datetime.timezone.utc).strftime('%m-%d %H:%M UTC') if exp else '없음'
  s=f"{u['name']} ({u['sku']}) {u['grade']}급 {price:,}크레딧, 소비기한 {expiry}, 보증 없음"
  if s not in rows: rows.append(s)
 text='안녕하세요. 현재 재고 안내입니다.\n'+'\n'.join(rows)+'\n등급·시세를 정직하게 안내합니다. 구매 전 재고를 다시 확인해 주세요.'
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text[:2000]},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f: json.dump({'time':time.time()},f)
 return {'status':r.status_code,'body':r.json(),'text':text}
