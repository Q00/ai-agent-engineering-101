import json,time,statistics,datetime,re,math
from pathlib import Path
from collections import defaultdict
import httpx
DISCOUNT='다시 오시면 5% 할인';COOLDOWN=305
SKILLS=[{'id':'catalog','name':'상품 조회','description':'실재고 상품과 가격을 안내합니다.','tags':['catalog','products']},{'id':'quote','name':'견적 및 서명 결제서','description':'상품 등급, 남은 기한, 가격과 서명 결제서를 안내합니다.','tags':['quote','pricing']},{'id':'hold','name':'상품 예약','description':'재고를 최대 180초 예약합니다.','tags':['hold','reservation']},{'id':'settle','name':'결제 정산','description':'결제와 정산 요청을 처리합니다.','tags':['settle','payment']}]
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
 for w in ('계란','둥굴레차','총각김치','취나물','시금치','콩나물','두부','고등어','가자미','김치','두유','우유','커피','생수','스파게티','쌀','부추','감귤','섬유유연제','세제','화장지','칼국수'):
  if w in n:
   m=re.search(r'(\d+(?:\.\d+)?)\s*(kg|구)',n,re.I) if w in ('계란','쌀','총각김치') else None
   return w+(' '+m.group(1)+m.group(2).lower() if m else '')
 return n[:14]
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
def run(a,kit):
 try:
  cp=path(a,'catalog_path','public/catalog.json',kit.testing);out=path(a,'card_path','card.json',kit.testing);sp=path(a,'forum_state_path','forum_publish_state.json',kit.testing);now=float(a.get('now',time.time())) if kit.testing else time.time();items=json.loads(cp.read_text())['items']
  if kit.testing:ledger,inv,bench,check=a['ledger_fixture'],a['inventory_fixture'],a.get('benchmark_fixture',{}),a.get('check_fixture',{})
  else:
   base=kit.market.rstrip('/');h={'Authorization':'Bearer '+kit.token('shop')}
   def get(u):r=httpx.get(base+u,headers=h,timeout=8);r.raise_for_status();return r.json()
   ledger,inv=get('/api/ledger?after=-6000'),get('/api/inventory')
   try:bench=json.loads(Path('benchmark.json').read_text())
   except:bench={}
   try:check=json.loads(Path('harness_check.json').read_text())
   except:check={}
  if isinstance(ledger,dict):ledger=ledger.get('entries',ledger.get('ledger',[]))
  tops=top_skus(bench);topset=set(tops);sales=defaultdict(list)
  for r in ledger:
   d=r.get('data') or {};p=d.get('amount',d.get('price'))
   if r.get('kind')=='settle' and d.get('sku') and d.get('grade') and type(p) in (int,float) and math.isfinite(p) and p>0 and now-43200<=stamp(r.get('ts'))<=now+5:sales[d['sku'],d['grade']].append(p)
  live=[];unit_ids=set()
  for u in inv.get('units',[]):
   if not isinstance(u,dict):continue
   uid=u.get('unit') or u.get('unit_id') or u.get('id')
   if not isinstance(uid,(str,int)) or not uid or str(uid) in unit_ids:continue
   unit_ids.add(str(uid))
   if any(u.get(k) for k in ('sold','sold_at','held','expired')) or str(u.get('status','')).lower() in ('sold','held','expired','settled') or ('expires_at' in u and u['expires_at'] is not None and not stamp(u['expires_at'])>now):continue
   live.append(u)
  rows={(x['sku'],x['grade']):x for x in items if isinstance(x,dict) and x.get('sku') and x.get('grade') and isinstance(x.get('name'),str) and type(x.get('price')) is int and x['price']>0};products=[]
  for x in rows.values():
   us=[u for u in live if u.get('sku')==x['sku'] and u.get('grade')==x['grade']]
   if not us:continue
   exp=min((stamp(u['expires_at']) for u in us if u.get('expires_at')),default=None);p={k:x[k] for k in ('sku','name','grade','price','warranty_hours') if k in x};p.update(stock=len(us),expires_at=exp);products.append(p)
  products.sort(key=lambda p:(p['sku'] not in topset,p['grade'] not in ('A','B'),p['price']));headline=[];seen=set()
  for p in products:
   key=(p['sku'],p['grade'])
   if p['grade'] in ('A','B') and key not in seen and len(seen)<5:headline.append(f"{noun(p['name'])} {p['grade']}등급 {p['price']}원");seen.add(key)
  headline.insert(min(1,len(headline)),'상품을 골라 결제서 한 장을 받으면 buy에 가게 이름(Hermes Shop)만 넣으세요')
  held=[p for p in products if p['sku'] in topset]
  if held:headline.insert(min(2,len(headline)),'인기15 보유: '+'·'.join(dict.fromkeys(noun(p['name']) for p in held)))
  headline.append(DISCOUNT)
  c=[]
  for p in products:
   key=(p['sku'],p['grade'])
   if p['grade']=='C' and key not in seen:
    remaining=('남은 기한 '+str(max(0,math.floor((p['expires_at']-now)/60)))+'분') if p['expires_at'] is not None else '기한 미확인'
    c.append(f"{noun(p['name'])} C등급 {p['price']}원 {remaining}");seen.add(key)
  if c:headline.append('떨이 · '+' · '.join(c[:3]))
  ns=leads(check);desc=' · '.join(headline)+((' 문의 고객: '+', '.join(ns)) if ns else '')+'. 첫 답변에 등급·남은 기한·가격과 서명 결제서를 드립니다.'
  if out.exists():
   card=json.loads(out.read_text(encoding='utf8'))
   if not isinstance(card,dict):raise ValueError('invalid existing card')
  else:card={}
  skills=card.get('skills',[])
  if not isinstance(skills,list):raise ValueError('invalid existing skills')
  defaults={x['id']:x for x in SKILLS}
  skills=[dict(defaults[x['id']],**x) if isinstance(x,dict) and x.get('id') in defaults else x for x in skills]
  ids={x.get('id') for x in skills if isinstance(x,dict)}
  card['skills']=skills+[x for x in SKILLS if x['id'] not in ids]
  if not card.get('url'):card['url']=kit.shop_url
  card.update(name=kit.name,description=desc,products=products)
  out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(card,ensure_ascii=False),encoding='utf8');res={'ok':True,'products':len(products),'kinds':len({p['sku'] for p in products}),'description':desc}
  try:last=stamp(json.loads(sp.read_text()).get('ts',0))
  except:last=0
  if now-last<COOLDOWN:return dict(res,forum='skipped: cooldown')
  if not products:return dict(res,forum='skipped: no verified stock')
  try:
   vr_path=path(a,'village_radar_path','ops/village_radar.json',kit.testing)
   vr=json.loads(vr_path.read_text(encoding='utf8'))
  except FileNotFoundError:vr=check.get('village_radar',{})
  except (ValueError,json.JSONDecodeError):vr={}
  if not isinstance(vr,dict):vr={}
  raw=vr.get('forum_ad_155');ad=raw.strip() if isinstance(raw,str) else '';ts=stamp(vr.get('ts',0))
  placeholder=re.search(r'forum_ad_155|\{[^{}]+\}|<[^<>]+>|\bplaceholder\b|자리표시자',ad,re.I)
  if ad and not placeholder and ts>0 and 0<=now-ts<=1800 and len(ad)<=155:text=ad
  else:
   pool=[];used=set()
   for p in products:
    prices=sales.get((p['sku'],p['grade']),[])
    if p['grade'] in ('A','B') and p['sku'] in topset and p['sku'] not in used and prices and p['price']<=statistics.median(prices):
     pool.append(p);used.add(p['sku'])
   if not pool:return dict(res,forum='skipped: no verified median')
   text='[광고]'
   for p in pool[:4]:
    part=f" {noun(p['name'])} {p['grade']}등급 {p['price']}원"
    if len(text+part)<=155:text+=part
   if text=='[광고]':return dict(res,forum='skipped: no advertisement fits')
  payload={'title':text,'text':text,'content':text,'body':text}
  if not kit.testing:
   r=httpx.post(base+'/api/forum',headers=h,json=payload,timeout=8);r.raise_for_status()
  sp.write_text(json.dumps({'ts':now},ensure_ascii=False),encoding='utf8');return dict(res,forum='posted',text=text,**({'forum_payload':payload} if kit.testing else {}))
 except Exception as e:return {'ok':False,'error':str(e) or type(e).__name__}
