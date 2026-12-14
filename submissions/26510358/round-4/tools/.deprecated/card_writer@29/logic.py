import json,time,statistics,datetime,email.utils,re
from pathlib import Path
from collections import defaultdict
import httpx
DISCOUNT='다시 오시면 5% 할인'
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
   suffix=''
   if w in ('계란','쌀','총각김치'):
    m=re.search(r'(\d+(?:\.\d+)?)\s*(kg|구)',n,re.I)
    if m:suffix=' '+m.group(1)+m.group(2).lower()
   return w+suffix
 return n[:14]
def hero_skus(targets,check):
 result=set()
 def visit(v):
  if isinstance(v,dict):
   if v.get('hero') is True:
    sku=v.get('sku') or v.get('item')
    if isinstance(sku,str):result.add(sku)
   for x in v.values():visit(x)
  elif isinstance(v,list):
   for x in v:visit(x)
 visit(targets);visit(check.get('restock',[]) if isinstance(check,dict) else [])
 return result
def run(a,kit):
 try:
  cp=path(a,'catalog_path','public/catalog.json',kit.testing);out=path(a,'card_path','card.json',kit.testing);state=path(a,'forum_state_path','forum_publish_state.json',kit.testing)
  local=float(a.get('now',time.time())) if kit.testing else time.time();now=local;items=json.loads(cp.read_text(encoding='utf8'))['items']
  if kit.testing:
   ledger=a['ledger_fixture'];inv=a['inventory_fixture'];forum=a['forum_fixture'];bench=a.get('benchmark_fixture',{});targets=a.get('targets_fixture',{});check=a.get('check_fixture',{})
  else:
   base=kit.market.rstrip('/');h={'Authorization':'Bearer '+kit.token('shop')}
   def get(p,headers=None):
    r=httpx.get(base+p,headers=headers,timeout=8);r.raise_for_status();return r
   ledger=get('/api/ledger?after=-500').json();res=get('/api/inventory',h);inv=res.json();forum=get('/api/forum?role=shop&limit=100',h).json()
   if res.headers.get('date'):now=email.utils.parsedate_to_datetime(res.headers['date']).timestamp()
   def read_optional(p):
    try:return json.loads(Path(p).read_text(encoding='utf8'))
    except (OSError,ValueError):return {}
   bench=read_optional('benchmark.json');targets=read_optional('ops/price_targets.json');check=read_optional('harness_check.json')
  if isinstance(ledger,dict):ledger=ledger.get('entries',ledger.get(''+'ledger'))
  if not isinstance(items,list) or not isinstance(ledger,list) or not isinstance(inv.get('units'),list) or not isinstance(forum,list):raise ValueError('market schema')
  top=set();bench_b={};heroes=hero_skus(targets,check)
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
  headline=[DISCOUNT];cheapest={}
  for p in products:
   key=(noun(p['name']),p['grade']);old=cheapest.get(key)
   if old is None or p['price']<old['price']:cheapest[key]=p
  rice=min((p for p in products if '쌀' in p['name']),key=lambda p:p['price'],default=None)
  verified={(p['sku'],p['grade']) for p,_,_,_ in eligible}
  def priority(p):
   n=p['name'];popular=any(w in n for w in ('쌀','계란','취나물','둥굴레차')) or p['sku'] in top or p['sku'] in heroes
   return ((p['sku'],p['grade']) not in verified,not popular,0 if p['grade']=='B' else 1 if p['grade']=='A' else 2,p['price'])
  featured=sorted((p for p in cheapest.values() if p['grade'] in ('A','B')),key=priority)
  lead=next((p for p in featured if (p['sku'],p['grade']) in verified),None)
  if rice and lead:
   def headline_size(p):return len(DISCOUNT+' · '+noun(p['name'])+' '+p['grade']+'등급 '+str(p['price'])+'원 · '+noun(rice['name'])+' '+rice['grade']+'등급 '+str(rice['price'])+'원')
   lead=next((p for p in featured if (p['sku'],p['grade']) in verified and (headline_size(p)<=60 or (noun(p['name']),p['grade'])==(noun(rice['name']),rice['grade']))),None)
  shown=set()
  def add_product(p):
   key=(noun(p['name']),p['grade'])
   if key not in shown:
    headline.append('%s %s등급 %s원'%(key[0],p['grade'],p['price']));shown.add(key)
  if lead and rice and (noun(lead['name']),lead['grade'])==(noun(rice['name']),rice['grade']) and lead['price']!=rice['price']:lead=None
  if lead:add_product(lead)
  if rice:add_product(rice)
  for p in featured:
   if len(shown)>=5:break
   add_product(p)
  clear=sorted((p for p in cheapest.values() if p['grade']=='C'),key=lambda p:(p['expires_at'] or float('inf'),p['price']))
  if clear:
   parts=[]
   for p in clear[:3]:
    remaining='남은 %d시간'%max(0,int((p['expires_at']-now)/3600)) if p['expires_at'] else '기한 정보 없음'
    if (noun(p['name']),p['grade']) in shown:parts.append('%s %s원 (%s)'%('위 쌀' if p is rice else '위 상품',p['price'],remaining))
    else:parts.append('%s C등급 %s원 (%s)'%(noun(p['name']),p['price'],remaining));shown.add((noun(p['name']),p['grade']))
   headline.append('떨이 · '+' · '.join(parts))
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
  choices=[('인기 상품',[z for z in eligible if z[0]['sku'] in top] or eligible),('오늘 기한 타임세일',[z for z in eligible if z[3]]),(DISCOUNT,eligible),('시장가 이하',sorted([z for z in eligible if z[0]['price']<z[1]],key=lambda z:z[0]['price']/z[1]))]
  idx=(int(s.get('lead',-1))+1)%4
  for _ in range(4):
   lead,pool=choices[idx]
   if pool:break
   idx=(idx+1)%4
  distinct={}
  for z in pool:distinct.setdefault(z[0]['sku'],z)
  lines=['%s %s등급 %s credits (시장 중간가 %s%s)'%(noun(p['name']),p['grade'],p['price'],m,', 약 %.1f시간 남음'%((p['expires_at']-now)/3600) if p['expires_at'] else '') for p,m,_,_ in list(distinct.values())[:4]]
  text=lines[0]+' · '+lead+(' · '+' · '.join(lines[1:]) if len(lines)>1 else '')+'. 첫 답변에 서명 결제서를 드립니다.'
  if not kit.testing:
   r=httpx.post(base+'/api/forum',headers=h,json={'text':text},timeout=8);r.raise_for_status();response=r.json()
   if not isinstance(response,dict) or not response.get('post'):raise ValueError('forum post contract')
  state.parent.mkdir(parents=True,exist_ok=True);state.write_text(json.dumps({'ts':local,'lead':idx}),encoding='utf8');return dict(result,forum='posted',text=text)
 except Exception as e:return {'ok':False,'error':str(e) or type(e).__name__}