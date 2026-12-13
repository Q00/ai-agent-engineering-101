import os,json,time,copy,datetime,re,tempfile
S='data/tables/stock.json'; D='data/tables/demand.json'; P='data/policy.json'; PR='data/tables/promo.json'; Q='data/meta/proposals.jsonl'; C='data/meta/changes.jsonl'
def load(p,default):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except FileNotFoundError:return default
def lines(p):
 try:
  with open(p,encoding='utf-8') as f:return [json.loads(x) for x in f if x.strip()]
 except FileNotFoundError:return []
def save(p,obj):
 os.makedirs(os.path.dirname(p),exist_ok=True); fd,tmp=tempfile.mkstemp(dir=os.path.dirname(p),prefix='.meta-')
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def append(p,obj):
 os.makedirs(os.path.dirname(p),exist_ok=True)
 with open(p,'a',encoding='utf-8') as f:f.write(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n');f.flush();os.fsync(f.fileno())
def latest(rows):
 d={}
 for x in rows:
  if isinstance(x,dict) and x.get('id'):d[x['id']]=x
 return d
def ts(x):
 if type(x) in (int,float) and x>0:return x
 if isinstance(x,str):
  try:
   if re.fullmatch(r'\d{4}-\d{2}-\d{2}',x):return datetime.datetime.strptime(x,'%Y-%m-%d').replace(tzinfo=datetime.timezone(datetime.timedelta(hours=9))).timestamp()
   return datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp() if ('+' in x[10:] or x.endswith('Z')) else None
  except ValueError:return None
 return None
def apply_change(stock,promo,p):
 c=p['change']; table=p['table']
 if table=='stock':
  items=stock['items']; sku=c.get('sku'); found=[x for x in items if x.get('sku')==sku]
  if c.get('field')=='item':
   if found or c.get('before') is not None or not isinstance(c.get('after'),dict):raise ValueError('stock conflict')
   if sku in [v.get('sku') if isinstance(v,dict) else v for v in stock.get('never_buy',[])]:raise ValueError('never_buy')
   items.append(copy.deepcopy(c['after']))
  else:
   if len(found)!=1 or c.get('field') not in ('status','kind') or found[0].get(c['field'])!=c.get('before'):raise ValueError('stock conflict')
   found[0][c['field']]=c['after']
 elif table=='promo':
  if c.get('field')!='focus' or promo.get('focus')!=c.get('before'):raise ValueError('promo conflict')
  promo['focus']=copy.deepcopy(c['after'])
 else:raise ValueError('unsupported table')
def evaluate(stock,policy,demand,sales,supply,proposals,changes,inventory,now,opts,promo):
 stock=copy.deepcopy(stock);promo=copy.deepcopy(promo);out=[];blocked=[];verdict=[]; cur=latest(proposals)
 keys={(x.get('table'),json.dumps(x.get('change'),sort_keys=True,ensure_ascii=False)) for x in cur.values() if x.get('status') in ('pending','applied')}
 def add(table,change,evidence,tier,cost=0):
  key=(table,json.dumps(change,sort_keys=True,ensure_ascii=False))
  if key in keys:return
  keys.add(key);p={'id':'m-%d-%d'%(now,len(out)+1),'at':now,'module':'결제·물류' if table=='stock' else '운영','table':table,'change':change,'evidence':evidence,'tier':tier,'status':'pending' if tier=='request' else 'applied','review_at':now+86400,'cost':cost}
  if tier=='self':apply_change(stock,promo,p)
  out.append(p)
 # Inventory must be a recent authoritative unit snapshot. Local supplies alone do not prove remaining units.
 valid=isinstance(inventory,dict) and inventory.get('authoritative') is True and ts(inventory.get('at')) is not None and 0<=now-ts(inventory['at'])<=300 and isinstance(inventory.get('units'),list)
 units=inventory['units'] if valid else []
 for x in stock.get('items',[]):
  if x.get('kind') not in ('시험','임시') or x.get('status')!='active':continue
  sku=x.get('sku'); start=ts(x.get('added_at'))
  if start is None or start>now:blocked.append(str(sku)+': added_at 불명 또는 미래');continue
  matched={s.get('order') for s in sales if s.get('sku')==sku and s.get('order') and ts(s.get('at')) is not None and start<=ts(s['at'])<=now}
  if x.get('kind')=='시험' and len(matched)>=opts['trial_sales_min']:add('stock',{'sku':sku,'field':'kind','before':'시험','after':'정식'},'추가 이후 확인 판매 %d건'%len(matched),'request')
  if not matched and now-start>opts['trial_idle_hours']*3600:
   if not valid:blocked.append(str(sku)+': 최신 권위 있는 잔존 단위 증거 없음; 중지 보류');continue
   oldids=set()
   for r in supply:
    if r.get('state')=='stocked' and r.get('sku')==sku and ts(r.get('at')) is not None and ts(r['at'])<=now-opts['trial_idle_hours']*3600:
     oldids.update(u.get('unit') if isinstance(u,dict) else u for u in r.get('units',[]))
   if any(u.get('sku')==sku and u.get('unit') in oldids for u in units if isinstance(u,dict)):add('stock',{'sku':sku,'field':'status','before':'active','after':'paused'},'추가 후 판매 0건, 48시간 넘은 입고 단위가 잔존','self')
 adj=policy.get('adjustable',{});floor=adj.get('display_min_retail',policy.get('display_min_retail'))
 known={x.get('sku') for x in stock.get('items',[])};never={x.get('sku') if isinstance(x,dict) else x for x in stock.get('never_buy',[])}
 for d in demand.get('items',[]):
  if not isinstance(d,dict) or not isinstance(d.get('no_stock'),(int,float)) or d['no_stock']<=opts['asks_min']:continue
  for cat in d.get('catalog',[]):
   sku=cat.get('sku');price=cat.get('list_price')
   if sku in known:continue
   if sku in never:blocked.append(str(sku)+': never_buy');continue
   if not isinstance(floor,(int,float)) or not isinstance(price,(int,float)):blocked.append(str(sku)+': 정가 또는 바닥 불명');continue
   if price<floor:blocked.append('%s: 정가 %s원은 진열 바닥 %s원 미만'%(sku,price,floor));continue
   blocked.append(str(sku)+': 카탈로그 부분일치 및 현재 재고 검증 불가; 추가 보류')
 if valid:
  stocked={u.get('sku') for u in units if isinstance(u,dict)}; ranked=[]
  for d in demand.get('items',[]):
   sku=d.get('our_sku'); asks=d.get('asks')
   if isinstance(sku,str) and sku in stocked and type(asks) is int and asks>0:ranked.append((asks,sku))
  if ranked:
   focus=[max(ranked)[1]]
   if promo.get('focus')!=focus:add('promo',{'field':'focus','before':copy.deepcopy(promo.get('focus')),'after':focus},'실재고가 있고 문의가 많은 SKU','self')
 else:blocked.append('홍보 focus: 최신 권위 있는 재고 증거 없어 보류')
 judged={c.get('proposal_id') for c in changes if c.get('kind')=='verdict'}
 for p in cur.values():
  if p.get('status')!='applied' or p.get('id') in judged or not ts(p.get('review_at')) or ts(p['review_at'])>now:continue
  start=ts(p.get('at')); end=ts(p.get('review_at')); sku=p.get('change',{}).get('sku')
  if not start or not sku or end<=start:verdict.append({'id':p.get('id'),'result':'보류','reason':'SKU 또는 비교 기간 불명'});continue
  span=end-start
  before=len({s.get('order') for s in sales if s.get('sku')==sku and s.get('order') and ts(s.get('at')) is not None and start-span<=ts(s['at'])<start})
  after=len({s.get('order') for s in sales if s.get('sku')==sku and s.get('order') and ts(s.get('at')) is not None and start<=ts(s['at'])<end})
  verdict.append({'kind':'verdict','proposal_id':p['id'],'at':now,'before_sales':before,'after_sales':after,'result':'유지' if after>=before else '되돌림 검토','reason':'동일 기간 확인 판매 비교; 자동 되돌림은 별도 충돌 검증 필요'})
 return out,blocked,verdict,stock,promo
def run(args,kit):
 op=args.get('op');dry=bool(args.get('dry_run')) or kit.testing
 if op not in ('review','list','apply','reject'):return {'ok':False,'error':'invalid_op'}
 try:
  rows=lines(Q);cur=latest(rows)
  if op=='list':return {'ok':True,'pending':[p for p in cur.values() if p.get('status')=='pending'][-20:],'applied':[p for p in cur.values() if p.get('status')=='applied'][-5:]}
  if op in ('apply','reject'):
   p=cur.get(args.get('id'))
   if not p or p.get('status')!='pending':return {'ok':False,'error':'pending 제안 없음'}
   now=int(time.time());z=dict(p,status='rejected' if op=='reject' else 'applied',decided_at=now)
   if op=='apply':
    if p.get('tier')!='request' or p.get('table')!='stock':return {'ok':False,'error':'unsupported proposal'}
    stock=load(S,None);promo=load(PR,{})
    apply_change(stock,promo,p)
    if not dry:save(S,stock);append(C,dict(z,kind='apply',proposal_id=p['id']))
   if not dry:append(Q,z)
   return {'ok':True,'dry_run':dry,'proposal':z,'stock_changed':op=='apply'}
  opts={'asks_min':args.get('asks_min',20),'trial_sales_min':args.get('trial_sales_min',2),'trial_idle_hours':args.get('trial_idle_hours',48)}
  if any(type(v) not in (int,float) or v<=0 for v in opts.values()):return {'ok':False,'error':'invalid_threshold'}
  stock=load(S,None);policy=load(P,None);demand=load(D,{});promo=load(PR,{})
  if not isinstance(stock,dict) or not isinstance(stock.get('items'),list) or not isinstance(policy,dict) or not isinstance(promo,dict):return {'ok':False,'error':'invalid input'}
  now=int(time.time());changes=lines(C)
  out,blocked,verdict,stock,promo=evaluate(stock,policy,demand,lines('data/customers.jsonl'),lines('data/supply.jsonl'),rows,changes,load('data/inventory.json',None),now,opts,promo)
  for p in out:
   while p['id'] in cur:p['id']+='x'
   cur[p['id']]=p
  if not dry:
   if any(p['tier']=='self' and p['table']=='stock' for p in out):save(S,stock)
   if any(p['tier']=='self' and p['table']=='promo' for p in out):save(PR,promo)
   for p in out:
    append(Q,p)
    if p['tier']=='self':append(C,dict(p,kind='apply',proposal_id=p['id']))
   for v in verdict:
    if v.get('kind')=='verdict':append(C,v)
  return {'ok':True,'dry_run':dry,'new':len(out),'self_applied':[p for p in out if p['tier']=='self'],'requests':[p for p in out if p['tier']=='request'],'blocked':blocked[:25],'verdicts':verdict[:20],'stock_changed':any(p['tier']=='self' and p['table']=='stock' for p in out)}
 except (ValueError,TypeError,KeyError,OSError,json.JSONDecodeError) as e:return {'ok':False,'error':str(e)[:250]}