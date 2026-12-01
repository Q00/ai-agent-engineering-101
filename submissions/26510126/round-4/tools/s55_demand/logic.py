import httpx,datetime,collections

def run(args,kit):
 day=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).replace(hour=0,minute=0,second=0,microsecond=0).timestamp(); c=httpx.Client(timeout=20); r=c.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}); r.raise_for_status(); owned={u['sku'] for u in r.json()['units']}; after=0; g=collections.defaultdict(list)
 while True:
  r=c.get(kit.market+'/api/ledger',params={'after':after,'limit':1000}); r.raise_for_status(); rows=r.json(); rows=rows if isinstance(rows,list) else rows.get('records',rows.get('ledger',[]))
  if not rows: break
  for x in rows:
   d=x.get('data',{}); sku=d.get('sku')
   if x.get('kind')=='settle' and x.get('ts',0)>=day and sku and sku not in owned and isinstance(d.get('amount'),(int,float)): g[sku].append({'seq':x['seq'],'amount':d['amount'],'grade':d.get('grade'),'name':d.get('name')})
  n=rows[-1]['seq']
  if n<=after: break
  after=n
 out=[{'sku':s,'count':len(ls),'recent':list(reversed(ls[-2:]))} for s,ls in g.items()]; out.sort(key=lambda x:x['count'],reverse=True)
 return {'day':day,'last_seq':after,'items':out[:int(args.get('limit',10))]}
