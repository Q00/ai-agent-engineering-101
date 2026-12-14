import httpx,statistics,time

def run(args,kit):
 r=httpx.get(kit.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=12);r.raise_for_status();b=r.json(); es=b if isinstance(b,list) else b.get('entries',[]); s={}
 for e in es:
  d=e.get('data',{}); k=d.get('item');p=d.get('amount')
  if e.get('kind')=='settle' and isinstance(k,str) and isinstance(p,(int,float)) and p>0:s.setdefault(k,[]).append(p)
 return {'entries':len(es),'top':[{'sku':k,'count':len(v),'median':statistics.median(v)} for k,v in sorted(s.items(),key=lambda kv:-len(kv[1]))[:30]],'sample':next((e for e in es if e.get('kind')=='settle'),None)}
