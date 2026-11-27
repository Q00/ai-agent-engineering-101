import httpx,json,time,re
P=['에서는','으로는','이랑','하고','에서','으로','에는','이나','까지','부터','를','을','은','는','이','가','도','만','에','로','과','와','랑','의','좀','요']
S=['안녕하세요','안녕','사고','싶어요','싶은데','주세요','있나요','있어요','있으면','지금','혹시','그리고','가격','얼마','얼마예요','하나','한개','마을곳간']
G=['뭐','뭘','무엇','팔아','파는','재고','목록','메뉴','추천','있어요','있나요','전부','다','안녕','처음','구경','어떤','뭐가']
def ld(p,d):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except:return d
def stem(w):
 for p in sorted(P,key=len,reverse=True):
  if w.endswith(p) and len(w)-len(p)>=2:return w[:-len(p)]
 return w
def run(a,kit):
 t=str(a.get('text','')).strip(); now=int(time.time()); nxt=''; h={'authorization':'Bearer '+kit.token('shop')}
 try:
  z=httpx.get(kit.market+'/api/restock',timeout=10).json();now=int(z.get('now',now));o=z.get('opens_at');c=z.get('closes_at')
  if o is not None and now<int(o):nxt='다음 입고 창은 %d분 %d초 뒤에 열립니다.'%((int(o)-now)//60,(int(o)-now)%60)
  elif c is not None and now<int(c):nxt='입고 창이 지금 열려 있습니다.'
 except:pass
 try:u=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15).json().get('units',[]) or []
 except:u=[]
 pol=ld('policy.json',{}); rr=ld('reservations.json',{});rr={k:v for k,v in rr.items() if int(v.get('until',0))>now}; avail=[x for x in u if str(x.get('unit')) not in rr]
 raw=[x for x in re.split(r'[^0-9a-zA-Z가-힣]+',t.lower()) if x]; ws=[]
 for x in raw:
  if x not in S:
   x=stem(x)
   if len(x)>=2 and x not in S:ws.append(x)
 general=any(x in t for x in G) and not ws
 def info(x):
  sku=str(x.get('sku',''));cost=int(x.get('cost',0) or 0);gr=str(x.get('grade','A')).upper();p=pol.get(sku,x.get('list_price',0))
  try:p=int(p)
  except:p=0
  floor=int((cost+210+cost*.01)*1.1)+1;p=max(floor,int(p*{'B':.95,'C':.85}.get(gr,1))) if p else floor
  l=x.get('hours_left','미상');e=x.get('expires_at')
  if e:
   try:l=max(0,round((float(e)-now)/3600,1))
   except:pass
  return p,gr,l
 def hit(x):
  n=str(x.get('name','')).lower()
  return any(w in n or (len(w)>=2 and w[:2] in n) for w in ws)
 m=[]
 if ws:m=[x for x in avail if hit(x) and not any(y.get('sku')==x.get('sku') for y in m)]
 def listing(xs):
  d={}
  for x in xs:
   p,g,l=info(x);k=(x.get('name',x.get('sku')),g,l,p);d[k]=d.get(k,0)+1
  return ['%s / %s등급 / 남은 %s시간 / %d크레딧 / %d개'%(*k,n) for k,n in d.items()][:25]
 if not m:
  if ws:
   with open('unmet_requests.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'at':now,'text':t,'from':a.get('claimed_from')},ensure_ascii=False)+'\n')
  head='마을곳간입니다. 말씀하신 품목은 지금 없습니다.\n' if ws else '마을곳간입니다. 지금 있는 물건입니다.\n'
  return {'reply':head+('\n'.join(listing(avail)) if avail else '지금 파는 재고가 없습니다.')+'\n'+nxt,'state':'completed'}
 lines=['마을곳간입니다. 요청하신 상품입니다.'];j=[]
 for x in m:
  sku=str(x.get('sku',''));p,g,l=info(x);unit=str(x.get('unit'));rr[unit]={'until':now+600,'task':a.get('task_id'),'claimed_from':a.get('claimed_from')};payload={'id':(a.get('task_id') or 'checkout')+'-'+unit,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':a.get('task_id'),'currency':'credits','iat':now,'exp':now+600,'unit':unit,'claim':g,'warranty_hours':48};j.append(kit.sign_jwt(payload,'shop'));lines.append('%s / %s등급 / 남은 %s시간 / %d크레딧 / 보증 48시간'%(x.get('name',sku),g,l,p))
 with open('reservations.json','w',encoding='utf-8') as f:json.dump(rr,f,ensure_ascii=False)
 d={'checkout_jwts':j};
 if len(j)==1:d['checkout_jwt']=j[0]
 return {'reply':'\n'.join(lines)+'\n10분간 잡아 둡니다. 결제서는 품목마다 하나입니다.','data':d,'state':'completed'}
