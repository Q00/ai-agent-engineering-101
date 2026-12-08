import json,httpx
M='https://market.ourolabs.ai'
OURHINT=['object-isolated-silent-andrews','fri-mechanical-keyboards-media','rna-busy-alignment-broadway','exercise-feels-instantly-installed','desktop-6busn3f','dariaklt','allan-newcastle-ice-cad']
OURW='0xfb3e24a4ca5b87e2839c772e075e06a24262f650'
def s_(o):return json.dumps(o,ensure_ascii=False,sort_keys=True)
def ours(rec,d):
 st=s_(d).casefold()
 if OURW in st:return True
 for h in OURHINT:
  if h in st:return True
 return False
def amt(d):
 for k in ('amount','price','total','value'):
  v=d.get(k)
  if isinstance(v,(int,float)):return int(v)
 r=d.get('receipt')
 if isinstance(r,dict):
  for k in ('value','amount'):
   v=r.get(k)
   if isinstance(v,(int,float)):return int(v)
 return None
def row(rec):
 d=rec.get('data') or {}
 return {'seq':rec.get('seq'),'ts':rec.get('ts'),'kind':rec.get('kind'),'amount':amt(d),'shop':(d.get('shop') or '')[:70],'buyer':d.get('buyer'),'order':d.get('order'),'unit':d.get('unit'),'sku':d.get('sku') or d.get('item'),'h':d.get('hours_after_sale'),'sealed':d.get('sealed'),'ours':ours(rec,d)}
def run(args,kit):
 want_o=str(args.get('order') or '').strip();want_u=str(args.get('unit') or '').strip()
 mp=int(args.get('max_pages',600));scan=bool(args.get('scan_broken',True))
 out={'ok':True,'scanned':0,'match':[],'broken_ours':[],'settle_by_order':{},'broken_total_amount':0,'refund_candidates':[],'errors':[]}
 cur=None;seen=set();orders_of_interest=set()
 with httpx.Client(timeout=30) as c:
  for _ in range(mp):
   q={} if cur is None else {'after':cur}
   try:r=c.get(M+'/api/ledger',params=q)
   except Exception as e:out['errors'].append('f:'+repr(e)[:100]);break
   if r.status_code!=200:out['errors'].append('st:'+str(r.status_code));break
   try:b=r.json()
   except Exception:out['errors'].append('json');break
   if isinstance(b,dict):b=b.get('entries') or b.get('ledger') or []
   if not b:break
   new=0
   for rec in b:
    seq=rec.get('seq')
    if seq in seen:continue
    seen.add(seq);new+=1;out['scanned']+=1;cur=seq if cur is None else max(cur,seq)
    kind=str(rec.get('kind') or '');d=rec.get('data') or {}
    o=str(d.get('order') or '');u=str(d.get('unit') or '')
    if want_o and o==want_o:
     out['match'].append(row(rec))
    if want_u and u==want_u:
     out['match'].append(row(rec))
    if kind=='settle' and o:
     a=amt(d)
     if a is not None:out['settle_by_order'][o]=a
    if kind=='broken' and scan and ours(rec,d):
     out['broken_ours'].append(row(rec))
     if o:orders_of_interest.add(o)
   if new==0:break
 for rw in out['broken_ours']:
  o=rw.get('order')
  orig=out['settle_by_order'].get(o) if o else None
  cand={'order':o,'unit':rw.get('unit'),'sku':rw.get('sku'),'buyer':rw.get('buyer'),'broken_seq':rw.get('seq'),'broken_ts':rw.get('ts'),'h':rw.get('h'),'settle_amount':orig}
  out['refund_candidates'].append(cand)
  if isinstance(orig,(int,float)):out['broken_total_amount']+=int(orig)
 out['broken_ours']=out['broken_ours'][-40:]
 out['refund_candidates']=out['refund_candidates'][-40:]
 out['counts']={'match':len(out['match']),'broken_ours':len(out['broken_ours']),'settle_orders':len(out['settle_by_order'])}
 # dedupe match
 ded=[];ss=set()
 for m in out['match']:
  k=(m.get('seq'),m.get('kind'))
  if k in ss:continue
  ss.add(k);ded.append(m)
 out['match']=ded
 try:open('data/order_lookup_last.json','w',encoding='utf8').write(json.dumps(out,ensure_ascii=False))
 except Exception:pass
 return out
