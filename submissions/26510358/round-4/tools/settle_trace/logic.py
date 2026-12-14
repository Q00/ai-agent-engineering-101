import httpx

def run(a,k):
 try:
  u=str(a['unit']); t=float(a['issued_at']); exact=[]; cur=None; floor=None; last=None
  def get(p):
   if k.testing:return a['fixture'][p]
   r=httpx.get(k.market.rstrip('/')+p,headers={'Authorization':'Bearer '+k.token('shop')},timeout=5);r.raise_for_status();return r.json()
  def ledger(n):
   x=get('/api/ledger?after='+str(n));r=x if isinstance(x,list) else x.get('entries',x.get('ledger'))
   if not isinstance(r,list):raise ValueError('ledger format')
   return r
  head=ledger(-1);tip=int(head[-1]['seq']) if head else 0;cur=max(0,tip-4200)
  for _ in range(35):
   rows=ledger(cur)
   if not rows:break
   for r in rows:
    seq=int(r['seq']);ts=float(r['ts']);floor=ts if floor is None else min(ts,floor);last=ts if last is None else max(ts,last);d=r.get('data') or {}
    if (d.get('unit')==u or u in (d.get('units') or [])) and r.get('kind') in ('settle','expire'):
     exact.append({'kind':r['kind'],'relative_s':round(ts-t,3),'ts':ts,'seq':seq})
   n=int(rows[-1]['seq'])
   if n<=cur:raise ValueError('ledger cursor stalled')
   cur=n
   if cur>=tip:break
  return {'ok':True,'exact':exact[-8:],'covers_issue':floor is not None and floor<=t<=last,'floor':floor,'tip_reached':cur>=tip}
 except Exception as e:return {'ok':False,'error':str(e)[:160]}
