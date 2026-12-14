import json,time,statistics,datetime,email.utils
from pathlib import Path
from collections import defaultdict
import httpx

DISCOUNT='다시 오시면 5% 할인'
EVENT='재방문 이벤트: 어젯밤 계란·두부 결제서 오류 사과, 지금 정상 판매 · 다시 문의하시면 5% 할인'
KST=datetime.timezone(datetime.timedelta(hours=9))

def path(a,k,d,test):
 p=Path(a.get(k,d))
 if test:
  if Path('tmp/test').resolve() not in p.resolve().parents:raise ValueError('invalid fixture path')
 elif str(p)!=d:raise ValueError('invalid path')
 return p

def stamp(v):
 try:return float(v)
 except (ValueError,TypeError):
  try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
  except ValueError:return 0

def noun(n):
 for w in ('계란','둥굴레차','총각김치','취나물','시금치','콩나물','두부','고등어','가자미','김치','두유','우유','커피','생수','스파게티','쌀','부추','감귤','섬유유연제','세제','화장지'):
  if w in n:
   suffix=next((' '+s for s in ('20구','2kg','5kg') if s in n and w in ('계란','쌀','총각김치')), '')
   return w+suffix
 return n[:14]

def run(a,kit):
 try:
  cp=path(a,'catalog_path','public/catalog.json',kit.testing);out=path(a,'card_path','card.json',kit.testing);state=path(a,'forum_state_path','forum_publish_state.json',kit.testing)
  local=float(a.get('now',time.time())) if kit.testing else time.time();now=local;items=json.loads(cp.read_text(encoding='utf8'))['items']
  if kit.testing:ledger=a['ledger_fixture'];inv=a['inventory_fixture'];forum=a['forum_fixture'];bench=a.get('benchmark_fixture',{})
  else:
   base=kit.market.rstrip('/');h={'Authorization':'Bearer '+kit.token('shop')}
   def get(p,headers=None):
    r=httpx.get(base+p,headers=headers,timeout=8);r.raise_for_status();return r
   ledger=get('/api/ledger?after=-500').json();res=get('/api/inventory',h);inv=res.json();forum=get('/api/forum?role=shop&limit=100',h).json()
   if res.headers.get('date'):now=email.utils.parsedate_to_datetime(res.headers['date']).timestamp()
   try:bench=json.loads(Path('benchmark.json').read_text(encoding='utf8'))
   except (OSError,ValueError):bench={}
  event=datetime.datetime.fromtimestamp(now,KST).date()==datetime.date(2026,11,30)
  if isinstance(ledger,dict):ledger=ledger.get('entries',ledger.get('ledger'))
  if not isinstance(items,list) or not isinstance(ledger,list) or not isinstance(inv.get('units'),list) or not isinstance(forum,list):raise ValueError('market schema')
  top=set();bench_b={}
  for e in (bench.get('top15') or []):
   v=(e.get('sku') or e.get('item')) if isinstance(e,dict) else e if isinstance(e,str) else None
   if isinstance(v,str):
    top.add(v)
    if isinstance(e,dict) and type(e.get('median_b')) in (int,float) and e['median_b']>0:bench_b[v]=e['median_b']
  sales=defaultdict(list)
  for row in ledger:
   if row.get('kind')!='settle' or row.get('round',4)!=4 or not now-43200<=stamp(row.get('ts'))<=now+5:continue
   d=row.get('data') or {};p=d.get('amount',d.get('price'))
   if d.get('sku') and d.get('grade') and type(p) in (int,float) and p>0:sales[d['sku'],d['grade']].append(p)
  live={u['unit']:u for u in inv['units'] if u.get('unit') and not any(u.get(k) for k in ('sold','sold_at','held','expired')) and str(u.get('status','')).lower() not in ('sold','held','expired','settled') and (not u.get('expires_at') or stamp(u['expires_at'])>now)}
  products=[];eligible=[];foods=set()
  for x in items:
   if not isinstance(x,dict) or not x.get('sku') or not x.get('grade') or not isinstance(x.get('name'),str) or type(x.get('price')) is not int or x['price']<=0:continue
   us=[live[u] for u in x.get('units',[]) if u in live and live[u].get('sku')==x['sku'] and live[u].get('grade')==x['grade']]
   if not us:continue
   p={k:x[k] for k in ('sku','name','grade','price','warranty_hours') if k in x};p['stock']=len(us);p['expires_at']=min((stamp(u['expires_at']) for u in us if u.get('expires_at')),default=None);products.append(p)
   if any(u.get('kind')=='food' for u in us):foods.add(p['sku'])
   prices=sales.get((x['sku'],x['grade']),[])
   if not prices and x['grade']=='B' and x['sku'] in bench_b:prices=[bench_b[x['sku']]]
   if not prices and x.get('time_sale') and p['sku'] in foods:prices=[v for g in ('A','B','C') for v in sales.get((x['sku'],g),[])]
   if prices:
    m=statistics.median(prices)
    if p['price']<=m:eligible.append((p,m,len(prices),p['sku'] in foods and p['expires_at'] is not None and 0<p['expires_at']-now<=43200 and 10*p['price']<=9*m))
  eligible.sort(key=lambda z:(z[0]['sku'] not in top,-z[2],noun(z[0]['name']),z[0]['grade']))
  first={(p['sku'],p['grade']):i for i,(p,*_) in enumerate(eligible)};products.sort(key=lambda p:first.get((p['sku'],p['grade']),len(first)))
  nouns=list(dict.fromkeys(noun(p['name']) for p,_,_,_ in eligible))[:8];flash=any(z[3] for z in eligible)
  kinds=len({p['sku'] for p in products});scope='식품 %d종'%len(foods) if foods else '진열 %d종'%kinds
  headline=[DISCOUNT]
  rice=[p for p,_,_,_ in eligible if '쌀' in p['name'] and '5kg' in p['name'].lower()]
  if rice:
   bygrade={}
   for p in rice:
    g=p['grade'];bygrade[g]=min(bygrade.get(g,p['price']),p['price'])
   headline.extend('쌀 5kg %s %s원'%(g,price) for g,price in sorted(bygrade.items(),key=lambda z:(z[1],z[0])))
  if event:headline.append(EVENT)
  headline.append(scope)
  if any(p['price']<m for p,m,_,_ in eligible):headline.append('일부 시장가보다 싸게')
  if flash:headline.append('오늘 기한 타임세일')
  desc=' · '.join(headline)+'. '+(' · '.join(nouns)+'. ' if nouns else '')+'첫 답변에 등급·남은 기한·가격·서명 결제서를 드립니다. 재방문 할인은 판매 하한까지 적용됩니다.'
  groups=[('side','반찬·김치',['김치','반찬','고등어']),('protein','계란·두부',['계란','두부','우유']),('vegetable','채소',['채소','나물','시금치','콩나물']),('staple','쌀·차·생활용품',[])];buckets=[[] for _ in groups]
  for p in products:
   i=next((j for j,g in enumerate(groups[:3]) if any(w in p['name'] for w in g[2])),3);buckets[i].append(p)
  skills=[]
  for (sid,title,_),b in zip(groups,buckets):
   listing=' · '.join('%s %s등급 %s credits'%(noun(p['name']),p['grade'],p['price']) for p in b) or '현재 해당 분류 재고 없음'
   skills.append({'id':'shop-'+sid,'name':title,'description':listing,'tags':[title,'상품 구매'],'examples':[b[0]['name']+' 구매하고 싶어요'] if b else [title+' 재고 있나요?']})
  out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps({'name':kit.name,'description':desc,'skills':skills,'products':products},ensure_ascii=False,indent=2),encoding='utf8')
  result={'ok':True,'products':len(products),'kinds':kinds,'description':desc};s=json.loads(state.read_text(encoding='utf8')) if state.exists() else {};last=stamp(s.get('ts'))
  for f in forum:
   if f.get('role')=='shop' and f.get('round',4)==4 and any(str(f.get(k,'')).casefold()==kit.name.casefold() for k in ('author','owner')):last=max(last,stamp(f.get('ts'))+local-now)
  if local-last<300:return dict(result,forum='skipped: cooldown')
  if not eligible:return dict(result,forum='skipped: no verified median')
  choices=[('지금 진열한 인기 상품',[z for z in eligible if z[0]['sku'] in top] or eligible),('오늘 기한 타임세일',[z for z in eligible if z[3]]),(DISCOUNT+' (판매 하한까지)',eligible),('시장 중간가보다 낮은 상품',sorted([z for z in eligible if z[0]['price']<z[1]],key=lambda z:z[0]['price']/z[1]))]
  idx=(int(s.get('lead',-1))+1)%4
  for _ in range(4):
   lead,pool=choices[idx]
   if pool:break
   idx=(idx+1)%4
  distinct={}
  for z in pool:distinct.setdefault(z[0]['sku'],z)
  lines=['%s %s등급 %s credits (시장 중간가 %s%s)'%(noun(p['name']),p['grade'],p['price'],m,', 약 %.1f시간 남음'%((p['expires_at']-now)/3600) if p['expires_at'] else '') for p,m,_,_ in list(distinct.values())[:4]]
  text=lead+': '+' · '.join(lines)+'. 첫 답변에 서명 결제서를 드립니다.'
  if event:text=EVENT+'\n'+text
  if not kit.testing:
   r=httpx.post(base+'/api/forum',headers=h,json={'text':text},timeout=8);r.raise_for_status();response=r.json()
   if not isinstance(response,dict) or not response.get('post'):raise ValueError('forum post contract')
  state.parent.mkdir(parents=True,exist_ok=True);state.write_text(json.dumps({'ts':local,'lead':idx}),encoding='utf8');return dict(result,forum='posted',text=text)
 except Exception as e:return {'ok':False,'error':str(e) or type(e).__name__}
