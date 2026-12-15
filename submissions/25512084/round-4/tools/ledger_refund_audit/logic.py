import json,httpx
M='https://market.ourolabs.ai'
OUR='dariaklt'
W='0xfb3e24a4ca5b87e2839c772e075e06a24262f650'
def s_(o):return json.dumps(o,ensure_ascii=False,sort_keys=True)
def run(args,kit):
 target=str(int(args.get('target_amount',2166)))
 max_pages=int(args.get('max_pages',600))
 out={'ok':True,'scanned':0,'broken_count':0,'broken':[],'text_hits':[],'our_settles':[],'our_supply_sum':0,'our_supply_n':0,'our_settle_sum':0,'our_settle_n':0,'errors':[]}
 cur=None;seen=set()
 with httpx.Client(timeout=30) as c:
  for _ in range(max_pages):
   q={} if cur is None else {'after':cur}
   try:r=c.get(M+'/api/ledger',params=q)
   except Exception as e:out['errors'].append('fetch:'+repr(e)[:120]);break
   if r.status_code!=200:out['errors'].append('st:'+str(r.status_code));break
   try:b=r.json()
   except Exception:out['errors'].append('json');break
   if isinstance(b,dict):b=b.get('entries') or b.get('ledger') or []
   if not b:break
   new=0
   for rec in b:
    seq=rec.get('seq')
    if seq in seen:continue
    seen.add(seq);new+=1;out['scanned']+=1
    cur=seq if cur is None else max(cur,seq)
    kind=str(rec.get('kind') or '');d=rec.get('data') or {}
    raw=s_(rec)
    if target in raw and len(out['text_hits'])<25:
     out['text_hits'].append({'seq':seq,'kind':kind,'ts':rec.get('ts'),'snippet':raw[:400]})
    if 'broken' in kind:
     out['broken_count']+=1
     if len(out['broken'])<40:
      out['broken'].append({'seq':seq,'ts':rec.get('ts'),'buyer':d.get('buyer'),'order':d.get('order'),'unit':d.get('unit'),'sku':d.get('sku') or d.get('item'),'amount':d.get('amount'),'h':d.get('hours_after_sale'),'shop':(d.get('shop') or '')[:60]})
    own=(d.get('shop')==OUR) or (OWN_W in s_(d).casefold() if False else False)
    if kind=='settle' and (d.get('shop')==OUR or OUR in s_(d) or W in s_(d).casefold()):
     a=d.get('amount')
     if isinstance(a,(int,float)):out['our_settle_sum']+=int(a);out['our_settle_n']+=1
     if len(out['our_settles'])<40:out['our_settles'].append({'seq':seq,'ts':rec.get('ts'),'amount':a,'buyer':d.get('buyer'),'order':d.get('order'),'unit':d.get('unit'),'sku':d.get('sku') or d.get('item')})
    if kind=='supply' and d.get('shop')==OUR:
     a=d.get('total') or d.get('amount')
     if isinstance(a,(int,float)):out['our_supply_sum']+=int(a);out['our_supply_n']+=1
   if new==0:break
 out['our_settles']=out['our_settles'][-25:]
 try:open('data/refund_audit_last.json','w',encoding='utf8').write(json.dumps(out,ensure_ascii=False))
 except Exception:pass
 return out
