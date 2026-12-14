import json,time,statistics,datetime,re,math
from pathlib import Path
from collections import defaultdict
import httpx
COOLDOWN=305
SKILLS=[{'id':'catalog','name':'상품 조회','description':'실재고 상품과 가격을 안내합니다.','tags':['catalog','products']},{'id':'quote','name':'견적 및 서명 결제서','description':'상품 등급, 남은 기한, 가격과 결제서 발급 가능 여부를 안내합니다.','tags':['quote','pricing']},{'id':'hold','name':'상품 예약','description':'재고를 최대 180초 예약합니다.','tags':['hold','reservation']},{'id':'settle','name':'결제 정산','description':'결제와 정산 요청을 처리합니다.','tags':['settle','payment']}]
def stamp(v):
 try:return float(v)
 except:
  try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
  except:return 0
def path(a,k,d,t):
 p=Path(a.get(k,d))
 if t and Path('tmp/test').resolve() not in p.resolve().parents:raise ValueError('invalid fixture path')
 if not t and str(p)!=d:raise ValueError('invalid path')
 return p
def noun(n):
 n=' '.join(n.split());compact=re.sub(r'\s+','',n)
 for w in ('사탕','캔디','계란','둥굴레차','총각김치','취나물','시금치','콩나물','두부','고등어','가자미','김치','두유','우유','커피','생수','스파게티','쌀','부추','감귤','섬유유연제','세제','화장지','칼국수'):
  if w not in compact or (w=='세제' and '입냄' in compact):continue
  m=re.search(r'(\d+(?:\.\d+)?)\s*(kg|mg|ml|g|l|구|개입|매입|팩|봉|병|롤|개)',n,re.I)
  label=w
  if w=='쌀':
   if not m and len(n)>60:return n
   variety=re.search(r'(새청무|신동진|삼광|추청|오대|고시히카리|일품|참드림|해들|알찬미|영호진미)',compact)
   if variety:label=variety.group(1)+'쌀'
  return label+(m.group(1)+m.group(2).lower() if m else '')
 return n if len(n)>60 else n[:24]
def leads(c):
 r=c.get('forum_leads',[]) if isinstance(c,dict) else []
 if isinstance(r,dict):r=list(r.values())
 z=[]
 for x in r if isinstance(r,list) else []:
  n=x if isinstance(x,str) else (x.get('name') or x.get('buyer')) if isinstance(x,dict) else None
  if isinstance(n,str) and n not in z:z.append(n)
 return z[:3]
def top_skus(b):
 r=b.get('top15',[]) if isinstance(b,dict) else []
 if isinstance(r,dict):r=list(r.values())
 z=[]
 for x in r if isinstance(r,list) else []:
  v=(x.get('sku') or x.get('product_sku') or x.get('id')) if isinstance(x,dict) else x
  if isinstance(v,str) and v not in z:z.append(v)
 return z[:15]
def uid(u):
 if isinstance(u,dict):u=u.get('unit') or u.get('unit_id') or u.get('id')
 return str(u) if isinstance(u,(str,int)) and not isinstance(u,bool) and str(u) else None
def booked(holds,now):
 result=set()
 def walk(x,key=None):
  if isinstance(x,list):
   for v in x:walk(v)
  elif isinstance(x,dict):
   explicit=any(k in x for k in ('unit','unit_id','units','unit_ids'))
   keyed=key is not None and any(k in x for k in ('expires_at','expires','until','expiresAt','expiry','exp','hold_until','status','active','buyer','buyer_id','hold_id'))
   if explicit or keyed:
    status=str(x.get('status','')).lower();expiry=next((x[k] for k in ('expires_at','expires','until','expiresAt','expiry','exp','hold_until') if k in x),None)
    active=x.get('active') is not False and status not in ('cancelled','canceled','expired','released','completed','settled','inactive','void') and not (expiry is not None and (stamp(expiry)>0 or expiry in (0,'0')) and stamp(expiry)<=now)
    if active:
     vals=x.get('units',x.get('unit_ids'))
     for v in vals if isinstance(vals,list) else [x if explicit else key]:
      i=uid(v)
      if i:result.add(i)
   else:
    for k,v in x.items():
     if k=='_sold':
      if isinstance(v,dict):result.update(str(z) for z,b in v.items() if b)
      elif isinstance(v,list):result.update(i for i in map(uid,v) if i)
     elif isinstance(v,(int,float,str)) and not isinstance(v,bool):
      if stamp(v)>now:result.add(str(k))
     else:walk(v,k)
 walk(holds);return result
def rows(page):
 if isinstance(page,dict):page=page.get('entries',page.get('ledger',[]))
 if not isinstance(page,list):raise ValueError('invalid ledger page')
 return page
def history(fetch,now):
 tail=rows(fetch(-1))
 if not tail:return []
 pin=max(r['seq'] for r in tail)
 if type(pin) is not int or pin<1:raise ValueError('invalid ledger sequence')
 end=pin;result=[];deadline=time.monotonic()+125
 while end>0:
  if time.monotonic()>deadline:raise ValueError('ledger verification timeout')
  start=max(0,end-500);page=rows(fetch(start))
  batch=[r for r in page if start<r['seq']<=end]
  batch.sort(key=lambda r:r['seq'])
  if [r['seq'] for r in batch]!=list(range(start+1,end+1)):raise ValueError('ledger sequence gap')
  times=[stamp(r.get('ts')) for r in batch]
  if any(not math.isfinite(t) or t<=0 for t in times):raise ValueError('invalid ledger timestamp')
  result.extend(batch)
  if times[0]<now-43200 or start==0:return result
  end=start
 return result
def run(a,kit):
 res=None
 try:
  cp=path(a,'catalog_path','public/catalog.json',kit.testing);out=path(a,'card_path','card.json',kit.testing);sp=path(a,'forum_state_path','forum_publish_state.json',kit.testing);hp=path(a,'holds_path','holds.json',kit.testing);now=float(a.get('now',time.time())) if kit.testing else time.time();items=json.loads(cp.read_text())['items']
  if kit.testing:ledger,inv,bench,check=a['ledger_fixture'],a['inventory_fixture'],a.get('benchmark_fixture',{}),a.get('check_fixture',{});holds=a.get('holds_fixture',json.loads(hp.read_text()) if hp.exists() else {})
  else:
   base=kit.market.rstrip('/');h={'Authorization':'Bearer '+kit.token('shop')}
   def get(u):
    r=httpx.get(base+u,headers=h,timeout=8);r.raise_for_status();return r.json()
   inv=get('/api/inventory');ledger=[]
   try:bench=json.loads(Path('benchmark.json').read_text())
   except:bench={}
   try:check=json.loads(Path('harness_check.json').read_text())
   except:check={}
   try:holds=json.loads(hp.read_text())
   except FileNotFoundError:holds={}
  try:last=stamp(json.loads(sp.read_text()).get('ts',0))
  except FileNotFoundError:last=0
  ledger_error=None
  if now-last>=COOLDOWN:
   try:
    if kit.testing:
     pages=a.get('ledger_pages_fixture')
     if pages is not None:ledger=history(lambda n:pages[str(n)],now)
     else:
      ledger=rows(ledger)
      if any('seq' in r for r in ledger):
       source=sorted(ledger,key=lambda r:r['seq'])
       ledger=history(lambda n:source[-1:] if n==-1 else [r for r in source if r['seq']>n][:500],now)
    else:ledger=history(lambda n:get('/api/ledger?after='+str(n)),now)
   except Exception as exc:ledger=[];ledger_error=str(exc) or type(exc).__name__
  else:ledger=[]
  tops=top_skus(bench);topset=set(tops);sales=defaultdict(list)
  for r in ledger:
   d=r.get('data') or {};p=d.get('amount',d.get('price'))
   if r.get('kind')=='settle' and d.get('sku') and d.get('grade') and type(p) in (int,float) and math.isfinite(p) and p>0 and now-43200<=stamp(r.get('ts'))<=now+5:sales[d['sku'],d['grade']].append(p)
  if now-last>=COOLDOWN:
   if kit.testing:
    inv=a.get('inventory_refresh_fixture',inv);holds=a.get('holds_refresh_fixture',holds)
   else:
    inv=get('/api/inventory');now=time.time()
    try:holds=json.loads(hp.read_text())
    except FileNotFoundError:holds={}
   items=json.loads(cp.read_text())['items']
  blocked=booked(holds,now);live={};seen_ids=set()
  for u in inv.get('units',[]):
   if not isinstance(u,dict):continue
   i=uid(u)
   if not i or i in seen_ids:continue
   seen_ids.add(i)
   if i in blocked or any(u.get(k) for k in ('sold','sold_at','held','expired','_sold')) or str(u.get('status','')).lower() in ('sold','held','expired','settled') or ('expires_at' in u and u['expires_at'] is not None and not stamp(u['expires_at'])>now+10800):continue
   live[i]=u
  products=[];used=set()
  for x in items:
   if not isinstance(x,dict) or not x.get('sku') or not x.get('grade') or not isinstance(x.get('name'),str) or type(x.get('price')) is not int or x['price']<=0 or not isinstance(x.get('units'),list):continue
   us=[]
   for entry in x['units']:
    i=uid(entry);u=live.get(i)
    if not i or i in used or not u or u.get('sku')!=x['sku'] or u.get('grade')!=x['grade']:continue
    if isinstance(entry,dict) and ((entry.get('sku') and entry['sku']!=x['sku']) or (entry.get('grade') and entry['grade']!=x['grade'])):continue
    costs=[v for v in (u.get('cost'),u.get('cost_price'),u.get('wholesale_price'),x.get('cost'),x.get('cost_price'),x.get('floor_price')) if type(v) in (int,float) and math.isfinite(v)]
    if costs and x['price']<max(costs):continue
    used.add(i);us.append(u)
   if not us:continue
   exp=min((stamp(u['expires_at']) for u in us if u.get('expires_at')),default=None);p={k:x[k] for k in ('sku','name','grade','price','warranty_hours') if k in x};p.update(stock=len(us),expires_at=exp);products.append(p)
  rank={sku:i for i,sku in enumerate(tops)}
  products.sort(key=lambda p:(p['sku'] not in topset,rank.get(p['sku'],len(tops)),p['grade'] not in ('A','B'),p['price']));headline=[];seen=set()
  for p in products:
   key=(p['sku'],p['grade'])
   if p['grade'] in ('A','B') and key not in seen and len(seen)<5:headline.append(f"{noun(p['name'])} {p['grade']}등급 {p['price']}원 재고 {p['stock']}개");seen.add(key)
  headline.insert(min(1,len(headline)),'상품명과 수량을 알려주시면 구매 가능 여부를 확인합니다')
  held=[p for p in products if p['sku'] in topset]
  if held:headline.insert(min(2,len(headline)),'인기15 보유: '+'·'.join(dict.fromkeys(noun(p['name']) for p in held)))
  c=[]
  for p in products:
   key=(p['sku'],p['grade'])
   if p['grade']=='C' and key not in seen:
    remaining=('남은 기한 '+str(max(0,math.floor((p['expires_at']-now)/60)))+'분') if p['expires_at'] is not None else '기한 미확인'
    c.append(f"{noun(p['name'])} C등급 {p['price']}원 재고 {p['stock']}개 {remaining}");seen.add(key)
  if c:headline.append('떨이 · '+' · '.join(c[:3]))
  desc=' · '.join(headline)+'. 등급·남은 기한·가격과 결제서 발급 가능 여부를 안내합니다.'
  if out.exists():
   card=json.loads(out.read_text(encoding='utf8'))
   if not isinstance(card,dict):raise ValueError('invalid existing card')
  else:card={}
  skills=card.get('skills',[])
  if not isinstance(skills,list):raise ValueError('invalid existing skills')
  defaults={x['id']:x for x in SKILLS};skills=[dict(defaults[x['id']],**x) if isinstance(x,dict) and x.get('id') in defaults else x for x in skills];ids={x.get('id') for x in skills if isinstance(x,dict)};card['skills']=skills+[x for x in SKILLS if x['id'] not in ids]
  for skill in card['skills']:
   if isinstance(skill,dict) and skill.get('id')=='quote' and skill.get('description')=='상품 등급, 남은 기한, 가격과 서명 결제서를 안내합니다.':skill['description']=defaults['quote']['description']
  if not card.get('url'):card['url']=kit.shop_url
  card.update(name=kit.name,description=desc,products=products);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(card,ensure_ascii=False),encoding='utf8');res={'ok':True,'card_saved':True,'products':len(products),'kinds':len({p['sku'] for p in products}),'description':desc}
  if now-last<COOLDOWN:return dict(res,forum='skipped: cooldown')
  if ledger_error is not None:return dict(res,forum='skipped: unverified ledger',reason=ledger_error)
  if not products:return dict(res,forum='skipped: no verified stock')
  pool=[];used_skus=set()
  for p in products:
   prices=sales.get((p['sku'],p['grade']),[])
   if p['grade'] in ('A','B') and p['sku'] in topset and p['sku'] not in used_skus and prices and p['price']<=statistics.median(prices):pool.append(p);used_skus.add(p['sku'])
  if not pool:return dict(res,forum='skipped: no verified median',reason='레이더 문구의 현재 진열·가격·수량을 신뢰할 수 없어 현재 재고와 거래 중앙값으로 검증된 행만 게시합니다.')
  header='[광고] Hermes Shop · 1개 기준 판매가→수수료 포함 총액';text=header
  pool.sort(key=lambda p:('쌀' not in noun(p['name']),rank[p['sku']]))
  for p in pool:
   price=p['price'];name=noun(p['name'])
   if not name:continue
   part=f" · {name} {p['grade']}{price:,}→{price+price//100+210:,}원 재고{p['stock']}개"
   if len(text+part)<=155:text+=part
  if text==header:return dict(res,forum='skipped: no advertisement fits')
  payload={'title':text,'text':text,'content':text,'body':text}
  if not kit.testing:
   r=httpx.post(base+'/api/forum',headers=h,json=payload,timeout=8);r.raise_for_status()
   if r.content and 'json' in r.headers.get('content-type','') and isinstance(r.json(),dict) and r.json().get('ok') is False:raise ValueError('forum rejected post')
   now=time.time()
  res.update(forum='posted',text=text)
  sp.write_text(json.dumps({'ts':now},ensure_ascii=False),encoding='utf8');return dict(res,**({'forum_payload':payload} if kit.testing else {}))
 except Exception as e:
  if res is not None:
   res.setdefault('forum','failed');return dict(res,error=str(e) or type(e).__name__)
  return {'ok':False,'card_saved':False,'error':str(e) or type(e).__name__}
