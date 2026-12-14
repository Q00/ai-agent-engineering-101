import time,json,httpx,collections

def reconcile_purchases(entries,book,shop,start,end):
 market=[]; local=[]; invalid=[]
 for e in entries:
  d=e.get('data',{})
  if e.get('kind')=='supply' and d.get('shop')==shop and start<=float(e.get('ts',0))<end:
   market.append({'id':str(d.get('tx_hash') or '').lower() or None,'amount':d.get('total'),'ts':e.get('ts'),'sku':d.get('sku'),'seq':e.get('seq')})
 for b in book:
  if b.get('type')=='supply' and b.get('status')=='bought' and start<=float(b.get('ts',0))<end:
   local.append({'id':str(b.get('tx_hash') or '').lower() or None,'amount':b.get('credits'),'ts':b.get('ts'),'sku':b.get('sku')})
 mg=collections.defaultdict(list);bg=collections.defaultdict(list)
 for x in market: (mg[x['id']] if x['id'] else invalid).append(x)
 for x in local: (bg[x['id']] if x['id'] else invalid).append(x)
 common=mg.keys() & bg.keys()
 return {'market_count':len(market),'book_count':len(local),'matched':[{'id':k,'market':mg[k],'book':bg[k]} for k in sorted(common)],'duplicates':[{'id':k,'entries':v} for k,v in bg.items() if len(v)>1],'book_only':[x for k in sorted(bg.keys()-mg.keys()) for x in bg[k]],'market_only':[x for k in sorted(mg.keys()-bg.keys()) for x in mg[k]],'unidentified':invalid,'amount_mismatch':[{'id':k,'market':mg[k],'book':bg[k]} for k in sorted(common) if len(mg[k])!=1 or len(bg[k])!=1 or mg[k][0]['amount']!=bg[k][0]['amount']]}

def run(args,kit):
 end=time.time();start=end-86400;entries=[];after=0;complete=False
 try:
  with httpx.Client(timeout=15) as c:
   for i in range(500):
    r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
    if not isinstance(page,list):raise ValueError('unexpected ledger response')
    if not page:complete=True;break
    entries.extend(page);n=max(int(e['seq']) for e in page)
    if n<=after:raise ValueError('ledger pagination stalled')
    after=n
    if max(float(e.get('ts',0)) for e in page)>=end:complete=True;break
  book=[]; errors=[]
  with open('data/book.jsonl',encoding='utf-8') as f:
   for n,line in enumerate(f,1):
    try:book.append(json.loads(line))
    except Exception:errors.append(n)
  result=reconcile_purchases(entries,book,kit.name,start,end)
  return {'ok':complete and not errors,'start_utc':start,'end_utc':end,'market_scan_complete':complete,'book_parse_errors':errors,'result':result}
 except Exception as e:return {'ok':False,'market_scan_complete':False,'error':str(e),'last_seq':after}
