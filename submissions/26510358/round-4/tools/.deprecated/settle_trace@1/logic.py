import httpx

def run(a,k):
 try:
  u=str(a['unit']); t=float(a['issued_at']); own={k.name.lower(),k.shop_url.rstrip('/').lower()}; exact=[]; nearby=[]; cur=-450
  def get(p):
   if k.testing:return a['fixture'][p]
   r=httpx.get(k.market.rstrip('/')+p,headers={'Authorization':'Bearer '+k.token('shop')},timeout=6);r.raise_for_status();return r.json()
  inv=get('/api/inventory');present=any(x.get('unit')==u for x in inv['units']);floor=None
  for _ in range(8):
   x=get('/api/ledger?after='+str(cur));rows=x if isinstance(x,list) else x.get('entries',x.get('ledger'))
   if not isinstance(rows,list):raise ValueError('ledger format')
   if not rows:break
   for r in rows:
    ts=float(r['ts']);floor=ts if floor is None else min(ts,floor);d=r.get('data') or {};kind=r.get('kind'); item=d.get('unit') or d.get('unit_id'); unit=item.get('unit') if isinstance(item,dict) else item
    if unit==u:exact.append({'kind':kind,'ts':ts,'relative_s':round(ts-t,3),'seq':r['seq']})
    if kind=='settle' and abs(ts-t)<600 and str(d.get('shop_url') or d.get('shop') or '').rstrip('/').lower() in own:nearby.append({'ts':ts,'relative_s':round(ts-t,3),'unit':unit,'sealed':bool(d.get('sealed'))})
   n=max(r['seq'] for r in rows)
   if n<=cur:raise ValueError('ledger cursor stalled')
   cur=n
  return {'ok':True,'present':present,'exact':exact[-8:],'nearby_own':nearby[-8:],'covers_issue':floor is not None and floor<=t}
 except Exception as e:return {'ok':False,'error':str(e)[:160]}
