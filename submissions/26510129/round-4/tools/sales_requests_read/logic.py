import httpx,json,os,datetime

def ts(v):
 try:return float(v)
 except (TypeError,ValueError):
  try:return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
  except Exception:return None

def summarize(rows,now):
 groups={};unknown=[]
 for r in rows:
  t=ts(r.get('at',r.get('ts')));who=str(r.get('from') or '')
  if t is None or not now-10800<=t<=now or 'owner-test' in who:continue
  word=r.get('word')
  if not word:
   unknown.append((t,str(r.get('text') or '')[:40]));continue
  word=str(word);g=groups.setdefault(word,{'word':word,'건수':0,'손님':set(),'마지막 시각':t});g['건수']+=1
  if who:g['손님'].add(who)
  g['마지막 시각']=max(g['마지막 시각'],t)
 out=[]
 for g in groups.values():out.append({'word':g['word'],'건수':g['건수'],'서로 다른 손님 수':len(g['손님']),'마지막 시각':g['마지막 시각']})
 out.sort(key=lambda g:(-g['건수'],-g['마지막 시각'],g['word']))
 unknown.sort(key=lambda x:x[0],reverse=True)
 return out[:15],[x[1] for x in unknown[:5]]

def merge_sealed(detail,sd):
 detail['sealed_detail']=sd
 for entry in (sd if isinstance(sd,list) else [sd]):
  if not isinstance(entry,dict):continue
  for key in ('data','details','payload'):
   if isinstance(entry.get(key),dict):detail.update(entry[key])

def run(args,kit):
 if kit.testing and 'fixture' in args:
  f=args['fixture'];a,b=summarize(f['rows'],f['now']);return {'unmet_requests':a,'unmet_unknown':b}
 if kit.testing and 'sealed_fixture' in args:
  d={};merge_sealed(d,args['sealed_fixture']);return d
 rows=[];after=0
 with httpx.Client(timeout=20) as c:
  rr=c.get(kit.market+'/api/restock');rr.raise_for_status();now=ts(rr.json()['now'])
  if now is None:raise ValueError('market clock missing')
  for _ in range(1000):
   r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
   if not isinstance(page,list):raise ValueError('unexpected ledger shape')
   if not page:break
   rows.extend(page);new=page[-1]['seq']
   if new<=after:raise ValueError('ledger did not advance')
   after=new
   if len(page)<500:break
  else:raise ValueError('ledger pagination limit')
  costs={}
  for x in rows:
   d=x.get('data',{})
   if x.get('kind')=='supply' and str(d.get('shop','')).lower()==kit.name.lower():
    units=d.get('units',[]);qty=d.get('qty',len(units))
    if qty:
     cost=(d.get('total',0)+d.get('storage',0)+d.get('fees',0))/qty
     for u in units:costs[u]=cost
  sales=[]
  for x in rows:
   d=x.get('data',{})
   if x.get('kind')!='settle':continue
   shop=str(d.get('shop','')).rstrip('/')
   if shop.lower()!=kit.name.lower() and shop!=kit.shop_url.rstrip('/') and not shop.lower().endswith('/shop/'+kit.name.lower()):continue
   detail=dict(d)
   if d.get('sealed'):
    sr=c.get(kit.market+'/api/ledger/sealed',params={'seq':x['seq']},headers={'authorization':'Bearer '+kit.token('shop')})
    if sr.is_success:merge_sealed(detail,sr.json())
   unit=detail.get('unit');cost=costs.get(unit);price=detail.get('amount');fee=detail.get('shop_fee')
   sales.append({'seq':x['seq'],'ts':x.get('ts'),'order':detail.get('order'),'unit':unit,'sku':detail.get('sku'),'name':detail.get('name'),'price':price,'unit_cost':cost,'shop_fee':fee,'cash_left':price-cost-fee if all(isinstance(v,(int,float)) for v in (price,cost,fee)) else None,'ledger_data':detail})
 try:
  with open('logs/sales.jsonl',encoding='utf-8') as f:seen={json.loads(line)['seq'] for line in f if line.strip()}
 except FileNotFoundError:seen=set()
 new=[x for x in sales if x['seq'] not in seen]
 if new and not kit.testing:
  os.makedirs('logs',exist_ok=True)
  with open('logs/sales.jsonl','a',encoding='utf-8') as f:
   for x in new:f.write(json.dumps(x,ensure_ascii=False)+'\n')
 requests=[]
 try:
  with open('unmet_requests.jsonl',encoding='utf-8') as f:
   for line in f:
    try:requests.append(json.loads(line))
    except ValueError:continue
 except FileNotFoundError:pass
 unmet,unknown=summarize(requests,now)
 return {'count':len(sales),'matches':sales[-30:],'new_logged':len(new) if not kit.testing else 0,'unmet_requests':unmet,'unmet_unknown':unknown,'last_seq':after,'market_now':now}
