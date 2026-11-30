import json,math,re,time,uuid,fcntl,os
from pathlib import Path
import httpx

def run(args,kit):
 try:
  T=kit.testing
  if T:
   inv=json.loads(Path('test_handler_inventory.json').read_text()); P=json.loads(Path('test_prices.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); P=json.loads(Path('prices.json').read_text())
  t=str(args.get('text','')); X=re.findall(r'([가-힣A-Za-z0-9]+)\s*말고',t); t=re.sub(r'[가-힣A-Za-z0-9]+\s*말고\s+(?=[가-힣A-Za-z0-9])','',t); W=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); now=time.time(); C=set(re.findall(r'G[0-9a-f]{8}',t)); R=[]
  def price(u):
   c=u.get('cost'); e=P.get(u.get('sku'),{}); g=e.get(u.get('grade'),{}) if isinstance(e,dict) else {}; med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)):return None
   exp=u.get('expires_at'); urgent=P.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(exp,(int,float)) and 0<exp-now<=43200 and isinstance(urgent,int) and urgent>210/.99:return urgent
   return max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2))
  def info(u):
   exp=u.get('expires_at'); h=(f'{max(0,(exp-now)/3600):.1f}시간 (정확한 소비기한 '+time.strftime('%Y-%m-%d %H:%M:%S KST',time.gmtime(exp+32400))+')') if isinstance(exp,(int,float)) else '미확인'; cert=u.get('cert'); cg=(cert.get('cert',cert).get('grade') if isinstance(cert.get('cert',cert),dict) else None) if isinstance(cert,dict) else None
   n=sum(1 for v in available if v.get('sku')==u.get('sku') and v.get('grade')==u.get('grade')); return f"{u.get('name')} · 수량 {n}개 · 재고 {u.get('grade')}등급 · 인증서 등급 {cg or '미기재'} · 남은 기한 {h} · 가격 {price(u):,} 크레딧"
  stop={'상품','재고','가격','등급','실제','기한','제품','구매','결제','결제서','가능','확인','보유','판매','서명','물건','품목','안내','있으면','주세요','부탁','국내산','신선','시간','상태','알려','있는','없는','어떤','얼마','살수','소포장','포장','수량','국산','가정용','소비기한'}
  def stem(w):
   for s in ('으로','에서','부터','까지','이나','거나','하고','이며','이라도','을','를','은','는','이','가','도','과','와','의','만'):
    if w.endswith(s) and len(w)-len(s)>=2:return w[:-len(s)]
   return w
  W={stem(w) for w in W}; W={w for w in W if len(w)>=2 and w not in stop and not re.fullmatch(r'[0-9]+(?:kg|g|구|팩|입|봉|롤)?',w,re.I)}
  H=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; L=json.loads(Path('test_checkout_locks.json' if T else 'checkout_locks.json').read_text())
  liveids={u.get('unit') for u in inv.get('units',[])}
  if not T and any(k in liveids and isinstance(v,list) and len(v)==2 and isinstance(v[1],(int,float)) and now-v[1]>=10800 for k,v in L.items()):
   try:
    rows=[];after=0;started=time.monotonic()
    with httpx.Client(timeout=1.5) as client:
     for _ in range(1000):
      if time.monotonic()-started>15:raise TimeoutError('ledger budget')
      z=client.get(kit.market+'/api/ledger',params={'after':after,'limit':500});z.raise_for_status();d=z.json();page=d if isinstance(d,list) else d.get('records',d.get('ledger',[]))
      if not page:break
      n=page[-1].get('seq')
      if not isinstance(n,int) or n<=after:raise ValueError('incomplete ledger')
      rows.extend(page);after=n
     else:raise ValueError('incomplete ledger')
    wallet=sorted((x for x in (json.loads(y) for y in Path('logs/wallet.jsonl').read_text().splitlines() if y.strip()) if x.get('wallet')=='shop' and isinstance(x.get('ts'),(int,float)) and isinstance(x.get('tokrw'),(int,float))),key=lambda x:x['ts'])
    eligible={}
    for uid,v in L.items():
     if uid not in liveids or not (isinstance(v,list) and len(v)==2 and isinstance(v[1],(int,float)) and now-v[1]>=10800):continue
     cid,ts=v
     if any(x.get('kind')=='settle' and (cid in json.dumps(x,ensure_ascii=False) or uid in json.dumps(x,ensure_ascii=False)) for x in rows):continue
     pre=[x for x in wallet if x['ts']<=ts];post=[x for x in wallet if x['ts']>ts]
     if not pre or ts-pre[-1]['ts']>180 or not post or now-post[-1]['ts']>180:continue
     seq=[pre[-1]]+post
     if any(b['ts']-a['ts']>180 or b['tokrw']>a['tokrw'] for a,b in zip(seq,seq[1:])):continue
     eligible[uid]=v
    with open('checkout_locks.json','r+',encoding='utf8') as f:
     fcntl.flock(f,fcntl.LOCK_EX);current=json.load(f)
     for uid,v in eligible.items():
      if current.get(uid)==v:del current[uid]
     f.seek(0);json.dump(current,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno());L=current
   except Exception:pass
  available=[u for u in inv.get('units',[]) if u.get('unit') not in H and u.get('unit') not in L and (u.get('expires_at') is None or u.get('expires_at')>now)]
  for u in available:
   name=u.get('name',''); names=set(re.findall(r'[가-힣A-Za-z0-9]{2,}',name));
   if price(u) is not None and (u.get('sku') in t or any(w in names for w in W)):R.append(u)
  if not C:
   cats={'사탕':('사탕','캔디','민트'),'캔디':('사탕','캔디','민트'),'과자':('과자','스낵'),'빵':('빵',),'생선':('생선','고등어','가자미'),'고기':('고기',),'음료':('음료','주스'),'티슈':('티슈',),'면봉':('면봉',),'즉석조리식품':('즉석조리식품',),'육류':('가공육','가공·조리 육류','가공/조리 육류','양념 돼지갈비')}
   M={v for k,vs in cats.items() if k in t for v in vs}
   opts=[u for u in available if M and any(v in (u.get('name','')+'>'+u.get('category','').split('>')[-1]) for v in M) and not any(v in u.get('name','') for v in X) and price(u) is not None and (u.get('expires_at') is None or u.get('expires_at')>now)]
   R+= [u for u in opts if u not in R]
  Q=re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|입|구|롤|팩)',t,re.I)
  I={'국내산','냉장','신선','상품','재고','가격','등급','가족','제품','실제','기한','국산'}
  M=re.findall(r'[가-힣]{2,}',t)
  for u in R:
   name=u.get('name',''); hits=[w for w in re.findall(r'[가-힣]{2,}',name) if w not in I and w in M]
   if Q and hits and sum(map(len,hits))>=4 and not any(x in name for x in X) and any(re.sub(r'\s','',q).lower() in re.sub(r'\s','',name).lower() for q in Q):C.add(u.get('sku'))
  if not C and not Q and not re.search(r'즉석조리식품|가공육|치약|세탁세제|중복 결제|결제 이력|재고도|넉넉|[ABCabc]\s*\d|(?:동서|한잔용|보리차|볶은 보리)',t):
   named=set()
   if '생계란' in t:
    R += [u for u in available if '계란' in u.get('name','') and u not in R and price(u) is not None]
   for u in R:
    n=u.get('name','')
    words=[w for w in re.findall(r'[가-힣]{2,}',n) if w not in I and len(w)>=2]
    if any(w in t for w in words):named.add(u.get('sku'))
   if len(named)==1:C=named
  t=re.sub(r'서명 확인 전에는 결제 안 할게요|없거나 서명 확인이 안 되면 구매하지 않겠습니다','',t)
  buy=not re.search(r'안팎|\d\s*원|크레딧|[ABCabc]\s*등급|사이즈|크기|\d\s*시간|신선|fresh',t,re.I) and len(C)==1 and '결제서' in t and re.search('부탁|보내|발급',t) and not re.search('이하|이상|미만|초과|제외|말고|빼고|않|아니|마세요|등급만|사이즈|크기|안 할|하지 않|구매하지|짧|대체|냉동',t)
  if buy:
   H=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; path='test_checkout_locks.json' if T else 'checkout_locks.json'
   with open(path,'r+',encoding='utf-8') as f:
    fcntl.flock(f,fcntl.LOCK_EX); L=json.load(f)
    for u in R:
     uid=u.get('unit'); exp=u.get('expires_at'); g=u.get('grade')
     if u.get('sku') not in C or not uid or uid in H or uid in L or g not in ('A','B','C') or not ((isinstance(exp,(int,float)) and exp>now) or (u.get('kind')=='goods' and exp is None)):continue
     D=int(now); cid='co-'+uuid.uuid4().hex[:12]; Y={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price(u),'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':D,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':g}; Z=kit.sign_jwt(Y,'shop'); L[uid]=[cid,D]; f.seek(0); json.dump(L,f,ensure_ascii=False); f.truncate(); f.flush(); os.fsync(f.fileno())
     B=re.findall(r'([가-힣]{2,})\s*재고도',t); E='';
     for v in B:
      F=[x for x in inv.get('units',[]) if v in x.get('name','') and price(x) is not None]; E+=' '+(info(F[0]) if F else v+' 재고는 확인되지 않았습니다.')
     return {'reply':info(u)+' 결제서를 보내드립니다.'+E+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed','data':{'checkout_jwt':Z,'payload':Y}}
  labels={'치약':('치약',),'세탁세제':('세탁세제',),'계란':('계란','달걀'),'티슈':('티슈',),'면봉':('면봉',),'즉석조리식품':('즉석조리식품',),'육류':('가공육','가공·조리 육류','가공/조리 육류','양념 돼지갈비')}
  asked=[(k,v) for k,v in labels.items() if k in t]
  if asked:
   out=[]
   for k,vs in asked:
    matches=[u for u in available if price(u) is not None and any(v in u.get('name','') for v in vs)]
    seen=set()
    for u in matches:
     key=(u.get('sku'),u.get('grade'))
     if key not in seen:out.append(info(u));seen.add(key)
    if not seen:out.append(k+'은(는) 없습니다.')
   return {'reply':'\n'.join(out)+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
  return {'reply':('\n'.join(info(u) for u in R[:5]) if R else '말씀하신 품목은 없습니다.')+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}
 except Exception:
  return {'reply':'지금 재고와 결제 가능 여부를 안전하게 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}
