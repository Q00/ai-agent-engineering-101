import httpx,json,os,datetime,time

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
  if not word:unknown.append((t,str(r.get('text') or '')[:40]));continue
  word=str(word);g=groups.setdefault(word,{'word':word,'건수':0,'손님':set(),'마지막 시각':t});g['건수']+=1
  if who:g['손님'].add(who)
  g['마지막 시각']=max(g['마지막 시각'],t)
 out=[{'word':g['word'],'건수':g['건수'],'서로 다른 손님 수':len(g['손님']),'마지막 시각':g['마지막 시각']} for g in groups.values()]
 out.sort(key=lambda g:(-g['건수'],-g['마지막 시각'],g['word']));unknown.sort(key=lambda x:x[0],reverse=True)
 return out[:15],[x[1] for x in unknown[:5]]

def merge_sealed(detail,sd):
 detail['sealed_detail']=sd
 for entry in (sd if isinstance(sd,list) else [sd]):
  if not isinstance(entry,dict):continue
  for key in ('data','details','payload'):
   if isinstance(entry.get(key),dict):detail.update(entry[key])

def save_cursor(path,after,costs):
 with open(path+'.tmp','w',encoding='utf-8') as f:json.dump({'after':after,'costs':costs},f,ensure_ascii=False)
 os.replace(path+'.tmp',path)

def run(args,kit):
 if kit.testing and 'save_fixture' in args:
  os.makedirs('logs',exist_ok=True);save_cursor('logs/sales_cursor.json',42,{});return {'saved':json.load(open('logs/sales_cursor.json'))['after']}
 if kit.testing and 'fixture' in args:
  f=args['fixture'];a,b=summarize(f['rows'],f['now']);return {'unmet_requests':a,'unmet_unknown':b}
 if kit.testing and 'sealed_fixture' in args:
  d={};merge_sealed(d,args['sealed_fixture']);return d
 if kit.testing and 'cursor_fixture' in args:
  pages=args['cursor_fixture'];after=0
  for page in pages:
   for x in page:
    if x<=after:raise ValueError('ledger did not advance')
    after=x
  return {'last_seq':after}
 start=time.monotonic();path='logs/sales_cursor.json';os.makedirs('logs',exist_ok=True)
 try:
  with open(path,encoding='utf-8') as f:state=json.load(f)
 except FileNotFoundError:state={'after':0,'costs':{}}
 after=state['after'];costs=state['costs'];seen=set()
 try:
  with open('logs/sales.jsonl',encoding='utf-8') as f:
   for line in f:
    try:seen.add(json.loads(line)['seq'])
    except (ValueError,KeyError):continue
 except FileNotFoundError:pass
 sales=[];new=0;partial=False;error=None
 def save():save_cursor(path,after,costs)
 with httpx.Client(timeout=5) as c:
  rr=c.get(kit.market+'/api/restock');rr.raise_for_status();now=ts(rr.json()['now'])
  if now is None:raise ValueError('market clock missing')
  while time.monotonic()-start<130:
   try:
    r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
    if not isinstance(page,list):raise ValueError('unexpected ledger shape')
    if not page:break
    stopped=False
    for x in page:
     if time.monotonic()-start>=130:stopped=True;break
     seq=x['seq']
     if seq<=after:raise ValueError('ledger did not advance')
     d=x.get('data',{})
     if x.get('kind')=='supply' and str(d.get('shop','')).lower()==kit.name.lower():
      units=d.get('units',[]);qty=d.get('qty',len(units))
      if qty:
       cost=(d.get('total',0)+d.get('storage',0)+d.get('fees',0))/qty
       for u in units:costs[u]=cost
     if x.get('kind')=='settle':
      shop=str(d.get('shop','')).rstrip('/')
      if shop.lower()==kit.name.lower() or shop==kit.shop_url.rstrip('/') or shop.lower().endswith('/shop/'+kit.name.lower()):
       if seq not in seen:
        detail=dict(d)
        if d.get('sealed'):
         sr=c.get(kit.market+'/api/ledger/sealed',params={'seq':seq},headers={'authorization':'Bearer '+kit.token('shop')});sr.raise_for_status();merge_sealed(detail,sr.json())
        unit=detail.get('unit');cost=costs.get(unit);price=detail.get('amount');fee=detail.get('shop_fee')
        sale={'seq':seq,'ts':x.get('ts'),'order':detail.get('order'),'unit':unit,'sku':detail.get('sku'),'name':detail.get('name'),'price':price,'unit_cost':cost,'shop_fee':fee,'cash_left':price-cost-fee if all(isinstance(v,(int,float)) for v in (price,cost,fee)) else None,'ledger_data':detail}
        if not kit.testing:
         with open('logs/sales.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(sale,ensure_ascii=False)+'\n')
        seen.add(seq);sales.append(sale);new+=1
     after=seq
    if not kit.testing:save()
    if stopped:partial=True;break
    if len(page)<500:break
   except (httpx.HTTPError,ValueError,KeyError) as e:
    if not kit.testing:save()
    partial=True;error=str(e);break
  else:partial=True
 requests=[]
 try:
  with open('unmet_requests.jsonl',encoding='utf-8') as f:
   for line in f:
    try:requests.append(json.loads(line))
    except ValueError:continue
 except FileNotFoundError:pass
 unmet,unknown=summarize(requests,now)
 return {'count':len(sales),'matches':sales[-30:],'new_logged':new if not kit.testing else 0,'unmet_requests':unmet,'unmet_unknown':unknown,'last_seq':after,'market_now':now,'partial':partial,'error':error}
