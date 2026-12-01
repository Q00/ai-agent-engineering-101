import httpx,datetime,collections,statistics

def run(args,kit):
 now=datetime.datetime.now(datetime.timezone.utc); kst=datetime.timezone(datetime.timedelta(hours=9)); day=now.astimezone(kst).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
 c=httpx.Client(timeout=20); inv=c.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}); inv.raise_for_status(); owned={u['sku'] for u in inv.json()['units']}
 after=0; groups=collections.defaultdict(list); scanned=0
 while True:
  r=c.get(kit.market+'/api/ledger',params={'after':after,'limit':1000}); r.raise_for_status(); rows=r.json(); rows=rows if isinstance(rows,list) else rows.get('records',rows.get('ledger',[]))
  if not rows: break
  scanned+=len(rows)
  for x in rows:
   d=x.get('data',{}); sku=d.get('sku')
   if x.get('kind')=='settle' and x.get('ts',0)>=day and sku and sku not in owned and isinstance(d.get('amount'),(int,float)): groups[sku].append({'seq':x['seq'],'ts':x['ts'],'amount':d['amount'],'grade':d.get('grade'),'name':d.get('name')})
  nxt=rows[-1]['seq']
  if nxt<=after: break
  after=nxt
 out=[]
 for sku,ls in groups.items():
  ls.sort(key=lambda x:x['ts'],reverse=True); out.append({'sku':sku,'name':ls[0]['name'],'count':len(ls),'recent':ls[:5]})
 out.sort(key=lambda x:x['count'],reverse=True)
 return {'kst_day_start':day,'scanned':scanned,'last_seq':after,'items':out[:40]}
