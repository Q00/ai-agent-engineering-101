import json,pathlib,time,httpx

def run(args,kit):
 p=pathlib.Path('state/forum_post.json'); p.parent.mkdir(exist_ok=True)
 try:s=json.loads(p.read_text())
 except:s={'last':'','i':0}
 b=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop')}
 inv=httpx.get(b+'/api/inventory',headers=h,timeout=15); inv.raise_for_status(); data=inv.json(); units=data.get('units',[]) if isinstance(data,dict) else []
 if not units:return {'posted':False,'reason':'no_inventory'}
 cat=httpx.get(b+'/api/catalog',timeout=15); cat.raise_for_status(); cd=cat.json(); products=cd.get('catalog',cd.get('items',cd.get('products',[]))) if isinstance(cd,dict) else cd
 by={str(x.get('sku',x.get('id',''))):x for x in products if isinstance(x,dict)}; out=[]
 for u in units:
  sku=str(u.get('sku','')); c=by.get(sku,{}); lp=int(c.get('list_price',u.get('list_price',0)) or 0); cost=int(u.get('cost',u.get('unit_cost',0)) or 0); price=max(round(lp*(.70 if str(u.get('grade','')).upper()=='C' else .78)),round(cost*1.01+210))
  try:
   e=float(u.get('expires_at')); e=e/1000 if e>2e10 else e; rem=max(0,int((e-time.time())//3600))
  except: rem='확인 불가'
  out.append(f"{u.get('name',sku)}({u.get('grade','')}, {rem}시간, {price}크레딧)")
 prefix=['현재 재고를 안내드립니다.','현재 진열 상품을 안내드립니다.','유통기한을 확인해 드립니다.','상담을 도와드립니다.'][int(s.get('i',0))%4]
 text=prefix+' '+'; '.join(out)+' 필요한 기간을 말씀하시면 맞는 단위를 골라 드립니다.'
 if len(text)>1800:text=text[:1790]+'…'
 if text==s.get('last'): text=text[:1750]+' 필요한 기간도 함께 알려 주세요.'
 r=httpx.post(b+'/api/forum',headers=h,json={'text':text,'refs':[]},timeout=15)
 if r.status_code==429:return {'posted':False,'wait':int(r.headers.get('retry-after','300'))}
 r.raise_for_status(); p.write_text(json.dumps({'last':text,'i':int(s.get('i',0))+1},ensure_ascii=False)); return {'posted':True,'text':text,'unit_count':len(units),'response':r.json()}
