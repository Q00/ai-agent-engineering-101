import os,json,time,copy,re,tempfile
S='data/tables/stock.json'; D='data/tables/demand.json'; P='data/policy.json'; PR='data/tables/promo.json'; Q='data/meta/proposals.jsonl'; C='data/meta/changes.jsonl'
def load(p,default=None):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except FileNotFoundError:return default
def lines(p):
 try:
  with open(p,encoding='utf-8') as f:
   out=[]
   for l in f:
    x=json.loads(l)
    if not isinstance(x,dict):raise ValueError('non-object '+p)
    out.append(x)
   return out
 except FileNotFoundError:return []
def save(p,x):
 os.makedirs(os.path.dirname(p),exist_ok=True); fd,tmp=tempfile.mkstemp(dir=os.path.dirname(p),prefix='.meta-')
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def append(p,x):
 os.makedirs(os.path.dirname(p),exist_ok=True)
 with open(p,'a',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
def latest(rows):
 d={}
 for x in rows:
  if x.get('id'):d[x['id']]=x
 return d
def num(x):return type(x) in (int,float) and x>=0
def evaluate(stock,policy,demand,sales,supply,proposals,now,opts):
 out=[]; blocked=[]; verdict=[]; items=stock.get('items',[]); known={x.get('sku') for x in items if isinstance(x,dict)}; never={x.get('sku') if isinstance(x,dict) else x for x in stock.get('never_buy',[])}
 active=latest(proposals); keys={(x.get('table'),json.dumps(x.get('change'),sort_keys=True,ensure_ascii=False)) for x in active.values() if x.get('status') in ('pending','applied')}
 def add(table,change,evidence,tier,cost=0):
  key=(table,json.dumps(change,sort_keys=True,ensure_ascii=False))
  if key in keys:return
  keys.add(key);out.append({'module':'결제·물류' if table=='stock' else '운영','table':table,'change':change,'evidence':evidence,'tier':tier,'status':'pending' if tier=='request' else 'applied','review_at':now+86400,'cost':cost})
 for x in items:
  if not isinstance(x,dict) or x.get('kind') not in ('시험','임시') or x.get('status')!='active':continue
  sku=x.get('sku'); start=x.get('added_at');
  if not num(start) or not start:blocked.append(str(sku)+': added_at 불명');continue
  matched=[s for s in sales if s.get('sku')==sku and num(s.get('at')) and start<=s['at']<=now]
  unique={s.get('order') for s in matched if s.get('order')}
  if x.get('kind')=='시험' and len(unique)>=opts['trial_sales_min']:
   add('stock',{'sku':sku,'field':'kind','before':'시험','after':'정식'},'추가 후 확인 판매 %d건'%len(unique),'request')
  if not matched and now-start>opts['trial_idle_hours']*3600:
   # No present-inventory feed is available offline: stocked events alone do not establish that a unit remains.
   old=[r for r in supply if r.get('state')=='stocked' and r.get('sku')==sku and num(r.get('at')) and r['at']<=now-opts['trial_idle_hours']*3600]
   if old:blocked.append(str(sku)+': 오래된 입고 기록은 있으나 현재 남은 단위를 오프라인 기록만으로 확증할 수 없어 중지 보류')
 adj=policy.get('adjustable',{}) if isinstance(policy,dict) else {}; floor=adj.get('display_min_retail',policy.get('display_min_retail')) if isinstance(adj,dict) else None
 if not num(floor) or floor<70000:blocked.append('진열 정가 바닥 정책 확인 불가: 품목 추가 제안 보류');floor=None
 for d in demand.get('items',[]) if isinstance(demand,dict) else []:
  if not isinstance(d,dict) or not num(d.get('no_stock')) or d['no_stock']<=opts['asks_min']:continue
  for cat in d.get('catalog',[]) if isinstance(d.get('catalog'),list) else []:
   if not isinstance(cat,dict):continue
   sku=cat.get('sku'); price=cat.get('list_price'); word=str(d.get('word',''))
   if sku in known:continue
   if sku in never:blocked.append(str(sku)+': never_buy');continue
   if floor is None or not num(price):blocked.append(str(sku)+': 정가 또는 바닥 불명');continue
   if price<floor:blocked.append('%s(%s): 정가 %s원은 진열 바닥 %s원 미만'%(sku,word,price,floor));continue
   blocked.append('%s(%s): 수요표 카탈로그 부분일치 오류·범주 및 실재고 미검증으로 제안 보류'%(sku,word))
 # A historical response of in_stock is not evidence of current inventory; do not change promo based on it.
 for p in active.values():
  if p.get('status')=='applied' and num(p.get('review_at')) and p['review_at']<=now and not p.get('verdict'):
   verdict.append({'id':p['id'],'result':'보류','reason':'전후 비교 구간과 현재 재고를 확인할 근거 부족; 자동 되돌림 없음'})
 return out,blocked,verdict
def run(args,kit):
 op=args.get('op'); dry=bool(args.get('dry_run')) or kit.testing
 if op not in ('review','list','apply','reject'):return {'ok':False,'error':'invalid_op'}
 try:
  rows=lines(Q); cur=latest(rows)
  if op=='list':return {'ok':True,'pending':[x for x in cur.values() if x.get('status')=='pending'][-20:],'applied':[x for x in cur.values() if x.get('status')=='applied'][-5:]}
  if op in ('apply','reject'):
   p=cur.get(args.get('id'))
   if not p or p.get('status')!='pending':return {'ok':False,'error':'pending 제안 없음'}
   if op=='apply':return {'ok':False,'error':'승인 적용 보류: 승인 출처를 도구에서 검증할 수 없으며 지원되는 안전한 변경이 없음'}
   z=dict(p,status='rejected',decided_at=int(time.time()))
   if not dry:append(Q,z)
   return {'ok':True,'dry_run':dry,'proposal':z}
  opts={'asks_min':args.get('asks_min',20),'trial_sales_min':args.get('trial_sales_min',2),'trial_idle_hours':args.get('trial_idle_hours',48)}
  if any(not num(v) or v<=0 for v in opts.values()):return {'ok':False,'error':'invalid_threshold'}
  stock=load(S); policy=load(P); demand=load(D,{})
  if not isinstance(stock,dict) or not isinstance(stock.get('items'),list) or not isinstance(policy,dict):return {'ok':False,'error':'stock_or_policy_invalid'}
  sales=lines('data/customers.jsonl');supply=lines('data/supply.jsonl');now=int(time.time())
  new,blocked,verdict=evaluate(stock,policy,demand,sales,supply,rows,now,opts)
  ids=set(cur);n=0
  for p in new:
   while True:
    n+=1;ident='m-%d-%d'%(now,n)
    if ident not in ids:break
   ids.add(ident);p.update({'id':ident,'at':now})
  if not dry:
   for p in new:append(Q,p)
   append(C,{'at':now,'kind':'review','new':len(new),'blocked':blocked,'verdicts':verdict})
  requests=[{'id':p['id'],'text':'요청 %s: %s / %s / 비용 약 %s원'%(p['id'],json.dumps(p['change'],ensure_ascii=False),p['evidence'],p['cost'])} for p in new if p['tier']=='request']
  return {'ok':True,'dry_run':dry,'new_count':len(new),'self_applied':[],'requests':requests[:20],'blocked':blocked[:30],'verdicts':verdict[:10],'stock_changed':False,'note':'수요표 SKU 매칭 오류와 실재고 증거 부족은 안전하게 보류. 입고 stocked만으로 현재 잔존을 확정하지 않음.'}
 except (OSError,ValueError,TypeError,KeyError) as e:return {'ok':False,'error':'input_or_write_error','detail':str(e)}