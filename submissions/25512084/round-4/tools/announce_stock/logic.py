import httpx,time

def run(args,kit):
 base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=10) as c:
   r=c.get(base+'/api/inventory',headers=headers); r.raise_for_status(); b=r.json(); b=b.get('body',b) if isinstance(b,dict) else {}; units=b.get('units',[]) if isinstance(b,dict) else []
   latest={}
   for x in units:
    if not isinstance(x,dict) or not (x.get('name') or x.get('sku')): continue
    key=str(x.get('sku') or x.get('name')); ts=x.get('supplied_at',0); ts=ts if isinstance(ts,(int,float)) else 0
    if key not in latest or ts>latest[key][0]: latest[key]=(ts,str(x.get('name') or x.get('sku')))
   if not latest:return {'posted':False,'reason':'재고 없음'}
   items=[v[1] for v in sorted(latest.values(),key=lambda v:v[0],reverse=True)[:6]]
   text='현재 판매 가능한 상품: '+' / '.join(items)+'. 원하시는 상품이나 종류를 말씀해 주시면 재고와 가격을 확인해 안내드릴게요.'
   fr=c.get(base+'/api/forum',params={'limit':100,'role':'shop'}); fr.raise_for_status(); posts=fr.json(); posts=posts if isinstance(posts,list) else posts.get('posts',[]) if isinstance(posts,dict) else []
   now=time.time(); wallet=str(kit.address('shop')).lower(); own=[]
   for p in posts:
    if not isinstance(p,dict):continue
    author=str(p.get('author','')); owner=str(p.get('owner','')); url=str(kit.shop_url).rstrip('/')
    ismine=(author==kit.name or owner==kit.name or author.lower()==wallet or owner.lower()==wallet or author.rstrip('/')==url or owner.rstrip('/')==url)
    if ismine and p.get('role') in (None,'shop'):own.append(p)
   for p in own:
    ts=p.get('ts')
    if isinstance(ts,(int,float)) and now-ts<300:return {'posted':False,'reason':'최근 게시물로 300초 제한 준수','post_id':p.get('id')}
    if p.get('text')==text:return {'posted':False,'reason':'동일한 재고 안내 중복 방지','post_id':p.get('id')}
   r=c.post(base+'/api/forum',headers=headers,json={'text':text})
   try:body=r.json()
   except Exception:body={'body':r.text[:500]}
   if r.status_code==429:return {'posted':False,'status':429,'reason':'포럼 게시 제한','evidence':body}
   if r.status_code>=400:return {'posted':False,'status':r.status_code,'evidence':body}
   return {'posted':True,'result':body,'items':items}
 except Exception as e:return {'posted':False,'error':str(e)[:400]}
