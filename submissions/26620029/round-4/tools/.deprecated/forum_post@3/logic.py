import json,pathlib,time,httpx

def run(args,kit):
 p=pathlib.Path('state/forum_post.json'); p.parent.mkdir(exist_ok=True)
 try:s=json.loads(p.read_text())
 except:s={'last':'','i':0}
 b=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop')}
 def get(path):
  r=httpx.get(b+path,headers=h,timeout=15); r.raise_for_status(); return r.json()
 inv=get('/api/inventory'); cat=get('/api/catalog')
 raw=inv.get('units',[]) if isinstance(inv,dict) else []
 units=[u for u in raw if isinstance(u,dict)]
 if not units:return {'posted':False,'reason':'no_inventory'}
 products=cat.get('catalog',cat.get('items',cat.get('products',[]))) if isinstance(cat,dict) else cat
 by={str(x.get('sku',x.get('id',''))):x for x in (products or []) if isinstance(x,dict)}
 out=[]
 for u in units:
  sku=str(u.get('sku',u.get('product_sku',u.get('id','')))); c=by.get(sku,{})
  lp=float(c.get('list_price',u.get('list_price',0)) or 0); grade=str(u.get('grade',c.get('grade','')))
  mult=.70 if grade.upper()=='C' else .78
  price=round(lp*mult)
  cost=float(u.get('unit_cost',u.get('cost',c.get('unit_cost',0))) or 0)
  price=max(price,round(cost*1.01+210))
  e=u.get('expires_at'); rem='확인 불가'
  try:
   x=float(e); x=x/1000 if x>2e10 else x; rem=f'{max(0,int((x-time.time())//3600))}시간'
  except: pass
  out.append(f"{u.get('name',c.get('name',sku))}({grade}, 남은 {rem}, {price}크레딧)")
 led=get('/api/ledger?after=-500'); entries=led.get('data',led.get('ledger',led.get('entries',[]))) if isinstance(led,dict) else []
 if isinstance(entries,dict): entries=entries.get('items',entries.get('entries',[]))
 shop='ddolcom 만물상'; refs=[]
 for x in entries or []:
  if not isinstance(x,dict): continue
  d=x.get('data',{}) if isinstance(x.get('data',{}),dict) else {}
  if d.get('shop')==shop or x.get('shop')==shop or (d.get('shop_url') and d.get('shop_url')==kit.shop_url):
   if x.get('kind')=='supply' or x.get('type')=='supply' or d.get('type')=='supply' or d.get('shop_url')==kit.shop_url or x.get('type')=='settle':
    if x.get('seq') is not None: refs.append(x['seq'])
 topics=['현재 재고를 안내드립니다.','현재 진열 상품을 안내드립니다.','유통기한을 확인해 드립니다.','상담을 도와드립니다.']
 text=topics[int(s.get('i',0))%len(topics)]+' '+'; '.join(out)+' 몇 식구인지, 언제까지 필요한지 말씀하시면 맞는 양을 골라 드립니다.'
 if text==s.get('last'): text+=' 필요한 기간도 함께 알려 주세요.'
 r=httpx.post(b+'/api/forum',headers=h,json={'text':text,'refs':refs[:10]},timeout=15)
 if r.status_code==429:
  wait=int(r.headers.get('retry-after','60')); time.sleep(min(wait,300)); r=httpx.post(b+'/api/forum',headers=h,json={'text':text,'refs':refs[:10]},timeout=15)
 r.raise_for_status(); p.write_text(json.dumps({'last':text,'i':int(s.get('i',0))+1},ensure_ascii=False)); return {'posted':True,'text':text,'refs':refs[:10],'unit_count':len(units),'response':r.json()}
