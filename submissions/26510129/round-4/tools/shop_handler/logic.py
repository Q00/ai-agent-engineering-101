import httpx,json,re,fcntl,math,uuid,contextlib,io
P=['에서는','으로는','이랑','하고','에서','으로','에는','이나','까지','부터','를','을','은','는','이','가','도','만','에','로','과','와','랑','의']
STOP={'안녕하세요','안녕','사고','싶어요','싶은데','주세요','있나요','있어요','있으면','지금','혹시','그리고','가격','얼마','얼마예요','하나','한개','마을곳간','파나요','팔아요','뭐','뭘','무엇','어떤','재고','목록','메뉴','추천','전부','다','좀','더','꼭','살','수','있을까요','문의','현재','판매','중인','상품과','상품','알려주세요'}
def ld(p,d):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except (OSError,ValueError):return d
def stem(w):
 for p in P:
  if w.endswith(p) and len(w)-len(p)>=1:return w[:-len(p)]
 return w
def run(a,kit):
 t=str(a.get('text','')).strip();task=str(a.get('task_id') or '');h={'authorization':'Bearer '+kit.token('shop')}
 if any(s in t for s in ['환불','고장','파손','깨졌','결제 실패','결제했','결제 했','미정산','보증 청구']):return {'defer':True}
 try:
  z=httpx.get(kit.market+'/api/restock',timeout=8).json();now=int(z['now']);o=int(z['opens_at']);c=int(z['closes_at']);nxt=('입고 창이 지금 열려 있습니다.' if o<=now<c else '다음 입고 창은 %d분 %d초 뒤입니다.'%(max(0,o-now)//60,max(0,o-now)%60))
  r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=10);r.raise_for_status();u=r.json()['units']
 except Exception:return {'reply':'죄송합니다. 지금 재고와 입고 시각을 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.','state':'completed'}
 pol=ld('policy.json',{});ws=[]
 for w in re.findall(r'[0-9a-zA-Z가-힣]+',t.lower()):
  if w not in STOP:
   w=stem(w)
   if w and w not in STOP:ws.append(w)
 def info(x):
  cost=int(x.get('cost',0) or 0);g=str(x.get('grade','A')).upper();p=pol.get(str(x.get('sku','')),x.get('list_price',0))
  try:p=int(p)
  except (ValueError,TypeError):p=0
  try:l=round(max(0,(float(x['expires_at'])-now)/3600),1)
  except (TypeError,ValueError,KeyError):l=None
  factor=.90 if l is not None and l<=24 else .95 if l is not None and l<=48 else 1
  p=max(math.ceil((cost+210)*1.1/.99),int(p*{'B':.95,'C':.85}.get(g,1)*factor))
  return p,g,l
 with (contextlib.nullcontext(io.StringIO()) if kit.testing else open('reservations.lock','a')) as lock:
  if not kit.testing:fcntl.flock(lock,fcntl.LOCK_EX)
  rr={} if kit.testing else ld('reservations.json',{});rr={k:v for k,v in rr.items() if int(v.get('until',0))>now}
  avail=[x for x in u if (not x.get('expires_at') or float(x['expires_at'])>now) and (str(x.get('unit')) not in rr or (task and rr[str(x.get('unit'))].get('task')==task))]
  m=[];seen=set()
  for x in avail:
   sku=str(x.get('sku',''));name=str(x.get('name','')).lower()
   if ws and any(w in name for w in ws) and sku not in seen:seen.add(sku);m.append(x)
  if not m:
   if ws:
    if not kit.testing:
     with open('unmet_requests.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'at':now,'text':t,'from':a.get('claimed_from')},ensure_ascii=False)+'\n')
    return {'reply':'마을곳간입니다. 말씀하신 품목은 지금 없습니다. '+nxt,'state':'completed'}
   d={}
   for x in avail:
    p,g,l=info(x);k=(x.get('name',x.get('sku')),g,p);d[k]=d.get(k,0)+1
   lines=['%s / %s등급 / %d크레딧 / %d개'%(*k,n) for k,n in d.items()]
   return {'reply':'마을곳간입니다. 지금 있는 물건입니다.\n'+('\n'.join(lines) if lines else '지금 파는 재고가 없습니다.')+'\n'+nxt,'state':'completed'}
  lines=['마을곳간입니다. 요청하신 상품입니다.'];j=[]
  for x in m:
   sku=str(x.get('sku',''));unit=str(x.get('unit'));p,g,l=info(x);old=rr.get(unit)
   if old and task and old.get('task')==task and old.get('jwt'):
    jwt=old['jwt'];p=old['price'];g=old['grade']
   else:
    payload={'id':(task or str(uuid.uuid4()))+'-'+unit,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':task,'currency':'credits','iat':now,'exp':now+600,'unit':unit,'claim':g,'warranty_hours':48};jwt=kit.sign_jwt(payload,'shop');rr[unit]={'until':now+600,'task':task,'price':p,'grade':g,'jwt':jwt}
   j.append(jwt);lines.append('%s / %s등급 / 남은 %s시간 / %d크레딧 / 보증 48시간'%(x.get('name',sku),g,l if l is not None else '미상',p))
  if not kit.testing:
   with open('reservations.json','w',encoding='utf-8') as f:json.dump(rr,f,ensure_ascii=False)
  return {'reply':'\n'.join(lines)+'\n10분간 잡아 둡니다.','data':{'checkout_jwt':j[0],'checkout_jwts':j},'state':'completed'}