import json,time,statistics,datetime,re
from pathlib import Path
from collections import defaultdict
import httpx
DISCOUNT='다시 오시면 5% 할인'
def path(a,k,d,test):
 p=Path(a.get(k,d))
 if test and Path('tmp/test').resolve() not in p.resolve().parents: raise ValueError('invalid fixture path')
 if not test and str(p)!=d: raise ValueError('invalid path')
 return p
def stamp(v):
 try:return float(v)
 except (ValueError,TypeError):
  try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
  except ValueError:return 0
def noun(n):
 for w in ('계란','둥굴레차','총각김치','취나물','시금치','콩나물','두부','고등어','가자미','김치','두유','우유','커피','생수','스파게티','쌀','부추','감귤','섬유유연제','세제','화장지','칼국수'):
  if w in n:
   m=re.search(r'(\d+(?:\.\d+)?)\s*(kg|구)',n,re.I) if w in ('계란','쌀','총각김치') else None
   return w+(' '+m.group(1)+m.group(2).lower() if m else '')
 return n[:14]
def leads(c):
 r=c.get('forum_leads',[]) if isinstance(c,dict) else []
 if isinstance(r,dict):r=list(r.values())
 out=[]
 for x in r if isinstance(r,list) else []:
  n=x if isinstance(x,str) else ((x.get('name') or x.get('buyer')) if isinstance(x,dict) else None)
  if isinstance(n,str) and n not in out:out.append(n)
 return out[:3]
def top_skus(b):
 r=b.get('top15',[]) if isinstance(b,dict) else []
 if isinstance(r,dict): r=list(r.items())
 out=[]
 for x in r:
  if isinstance(x,dict): v=x.get('sku') or x.get('product_sku') or x.get('id')
  elif isinstance(x,(list,tuple)) and x: v=x[0]
  else:v=x
  if isinstance(v,str) and v not in out:out.append(v)
 return out[:15]
def remaining(u,now):return '' if not u else f' 남은 {max(0,(stamp(u)-now)/3600):.1f}시간'
def run(a,kit):
 try:
  cp=path(a,'catalog_path','public/catalog.json',kit.testing);out=path(a,'card_path','card.json',kit.testing);sp=path(a,'forum_state_path','forum_publish_state.json',kit.testing);now=float(a.get('now',time.time())) if kit.testing else time.time();items=json.loads(cp.read_text())['items']
  if kit.testing: ledger,inv,bench,check=a['ledger_fixture'],a['inventory_fixture'],a.get('benchmark_fixture',{}),a.get('check_fixture',{})
  else:
   base=kit.market.rstrip('/');h={'Authorization':'Bearer '+kit.token('shop')}
   def get(p):
    r=httpx.get(base+p,headers=h,timeout=8);r.raise_for_status();return r.json()
   ledger,inv=get('/api/ledger?after=-6000'),get('/api/inventory')
   try:bench=json.loads(Path('benchmark.json').read_text())
   except Exception:bench={}
   try:check=json.loads(Path('harness_check.json').read_text())
   except Exception:check={}
  if isinstance(ledger,dict):ledger=ledger.get('entries',ledger.get('ledger',[]))
  tops=top_skus(bench);topset=set(tops);med={e['sku']:e.get('median_b',0) for e in bench.get('top15',[]) if isinstance(e,dict) and isinstance(e.get('sku'),str)};sales=defaultdict(list)
  for r in ledger:
   d=r.get('data') or {};p=d.get('amount',d.get('price'))
   if r.get('kind')=='settle' and d.get('sku') and d.get('grade') and type(p) in (int,float) and now-43200<=stamp(r.get('ts'))<=now+5:sales[d['sku'],d['grade']].append(p)
  live=[u for u in inv.get('units',[]) if u.get('unit') and not any(u.get(k) for k in ('sold','sold_at','held','expired')) and str(u.get('status','')).lower() not in ('sold','held','expired','settled') and (not u.get('expires_at') or stamp(u['expires_at'])>now)]
  rows={(x['sku'],x['grade']):x for x in items if isinstance(x,dict) and x.get('sku') and x.get('grade') and isinstance(x.get('name'),str) and type(x.get('price')) is int and x['price']>0};products=[];eligible=[]
  for x in rows.values():
   us=[u for u in live if u.get('sku')==x['sku'] and u.get('grade')==x['grade']]
   if not us:continue
   exp=min((stamp(u['expires_at']) for u in us if u.get('expires_at')),default=None);p={k:x[k] for k in ('sku','name','grade','price','warranty_hours') if k in x};p.update(stock=len(us),expires_at=exp);products.append(p);prices=sales.get((x['sku'],x['grade']),[]) or ([med[x['sku']]] if x['grade']=='B' and med.get(x['sku']) else [])
   if prices and x['price']<=statistics.median(prices):eligible.append((p,statistics.median(prices),len(prices)))
  products.sort(key=lambda p:(p['sku'] not in topset,p['grade'] not in ('A','B'),p['price']));headline=[DISCOUNT];seen=set()
  for p in products:
   if p['grade'] in ('A','B') and len(seen)<5 and p['sku'] not in seen:headline.append(f"{noun(p['name'])} {p['grade']}등급 {p['price']}원");seen.add(p['sku'])
  clear=[p for p in products if p['grade']=='C']
  if clear:headline.append('떨이 · '+' · '.join(f"{noun(p['name'])} C등급 {p['price']}원{remaining(p.get('expires_at'),now)}" for p in clear[:3]))
  held=[p for p in products if p['sku'] in topset]
  if held:headline.append('인기15 보유: '+'·'.join(dict.fromkeys(noun(p['name']) for p in held[:15])))
  ns=leads(check);leadmsg=(' 문의 고객: '+', '.join(ns)) if ns else ''
  desc=' · '.join(headline)+leadmsg+'. 첫 답변에 등급·남은 기한·가격·서명 결제서를 드립니다. 결제할 때 buy에는 가게 이름(Hermes Shop)만 넣으세요.'
  skills=[{'id':'inventory_checkout','name':'실재고 확인 및 당일 결제서 발행','description':'실시간 재고를 확인하고 당일 결제서를 발행합니다.'},{'id':'top15_staples','name':'인기15 상시품 우선 진열','description':'인기15 상품과 상시 판매 품목을 우선 진열합니다.'},{'id':'warranty_24h','name':'24시간 보증 안내','description':'판매 상품의 24시간 보증 조건을 안내합니다.'}];out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps({'name':kit.name,'description':desc,'skills':skills,'products':products},ensure_ascii=False),encoding='utf8');result={'ok':True,'products':len(products),'kinds':len({p['sku'] for p in products}),'description':desc};last=stamp(json.loads(sp.read_text()).get('ts')) if sp.exists() else 0
  if now-last<300:return dict(result,forum='skipped: cooldown')
  pool=[];used=set()
  for p in products:
   if p['sku'] in topset and p['sku'] not in used:pool.append((p,med.get(p['sku'],0),0));used.add(p['sku'])
  for p,m,n in eligible:
   if p['sku'] not in used:pool.append((p,m,n));used.add(p['sku'])
  if not pool:return dict(result,forum='skipped: no verified median')
  text=(ns[0]+'님, ' if ns else '')+' · '.join(f"{noun(p['name'])} {p['grade']}등급 {p['price']} credits" for p,_,_ in pool[:4])+' · 인기 상품 안내. 첫 답변에 서명 결제서를 드립니다.'
  if not kit.testing:
   r=httpx.post(base+'/api/forum',headers=h,json={'text':text},timeout=8);r.raise_for_status()
  sp.write_text(json.dumps({'ts':now,'lead':0}),encoding='utf8');return dict(result,forum='posted',text=text)
 except Exception as e:return {'ok':False,'error':str(e) or type(e).__name__}