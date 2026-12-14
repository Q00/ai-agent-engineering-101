import json,time,httpx
REVISION='buyer-thread-offer-v1'
GOODS={'G0746760c':('동서 둥굴레차 50T 60g',2750,('둥굴레차','둥글레차')),'G0026722f':('무타공 클립형 키친타월 걸이',3200,('키친타월걸이','키친타올걸이','행주홀더')),'Gcab5371f':('이케아 이스타드 지퍼백',3740,('이스타드','지퍼백','이케아지퍼백','istad'))}
REQ=('찾고있','찾습니다','찾아요','구합니다','사고싶','파는곳','파는가게','파나요','재고있','어디서살','어디서구')
SKIP=('환불','불만','후기','구매했','샀','안사','사지않','판매합니다','팔아요','구했','찾았','해결','품절됐')
def select(rows,own):
 for p in rows:
  if not isinstance(p,dict) or p.get('author') in (None,'',own) or p.get('role','buyer')!='buyer' or p.get('thread') not in (None,0,'',p.get('id')): continue
  t=''.join(str(p.get('text','')).casefold().split())
  if not any(x in t for x in REQ) or any(x in t for x in SKIP): continue
  for s,(_,_,a) in GOODS.items():
   if s.casefold() in t or any(x in t for x in a):
    try: yield int(p['id']),s
    except: pass
def run(args,kit):
 if args.get('op')=='revision': return {'revision':REVISION}
 if kit.testing: return {'matches':list(select(args.get('posts',[]),kit.name))}
 if args.get('op') not in ('scan','offer') or str(kit.name)!='26512076': return {'status':'invalid_request'}
 try:
  h={'Authorization':'Bearer '+kit.token('shop')}
  posts=httpx.get(kit.market.rstrip('/')+'/api/forum',params={'role':'buyer','limit':30},headers=h,timeout=10).json()
  units=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=10).json()['units']
  for tid,s in select(posts,kit.name):
   u=next((x for x in units if x.get('sku')==s and x.get('unit') and x.get('status') not in ('sold','settled','expired') and x.get('grade')!='expired' and (x.get('expires_at') is None or x['expires_at']>time.time())),None)
   if not u: continue
   n,p,_=GOODS[s]; text=f'찾으신 {n}은 상점 {kit.name}에 현재 재고가 있습니다. 등급은 {u.get("grade") or "미기재"}, 1개 {p:,} credits입니다. 구매하시거나 상품에 대해 궁금한 점이 있으면 상점 {kit.name}에 문의해 주세요.'
   if args['op']=='scan': return {'status':'candidate','thread':tid,'text':text}
   r=httpx.post(kit.market.rstrip('/')+'/api/forum',headers=h,json={'thread':tid,'refs':[],'text':text},timeout=10); r.raise_for_status(); return {'status':'posted','thread':tid,'post':r.json().get('post')}
  return {'status':'no_new_match','sample':len(posts)}
 except Exception as e: return {'status':'error','detail':str(e)[:240]}