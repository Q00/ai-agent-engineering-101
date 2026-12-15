import json,httpx
M='https://market.ourolabs.ai'
OURHINT=['object-isolated-silent-andrews','fri-mechanical-keyboards-media','rna-busy-alignment-broadway','exercise-feels-instantly-installed','desktop-6busn3f','dariaklt','allan-newcastle-ice-cad']
OURW='0xfb3e24a4ca5b87e2839c772e075e06a24262f650'
def s_(o):return json.dumps(o,ensure_ascii=False,sort_keys=True)
def ours(d):
 st=s_(d).casefold()
 if OURW in st:return True
 for h in OURHINT:
  if h in st:return True
 return False
def amt(d):
 for k in ('amount','price','total','value'):
  v=d.get(k)
  if isinstance(v,(int,float)):return int(v)
 return None
def run(args,kit):
 want_o=str(args.get('order') or '').strip();want_u=str(args.get('unit') or '').strip();mp=int(args.get('max_pages',600))
 out={'ok':True,'scanned':0,'match':[],'broken_ours':[],'settle_by_order':{},'refund_candidates':[],'errors':[]}
 cur=None;seen=set()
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
    if (want_o and o==want_o) or (want_u and u==want_u):
     out['match'].append({'seq':seq,'ts':rec.get('ts'),'kind':kind,'amount':amt(d),'buyer':d.get('buyer'),'order':o,'unit':u,'sku':d.get('sku') or d.get('item'),'h':d.get('hours_after_sale'),'shop':(d.get('shop') or '')[:60]})
    if kind=='settle' and o:
     a=amt(d)
     if a is not None:out['settle_by_order'][o]=a
    if kind=='broken' and ours(d):
     out['broken_ours'].append({'seq':seq,'ts':rec.get('ts'),'order':o,'unit':u,'sku':d.get('sku') or d.get('item'),'buyer':d.get('buyer'),'h':d.get('hours_after_sale')})
   if new==0:break
 seen_o=set()
 for rw in out['broken_ours']:
  o=rw.get('order');orig=out['settle_by_order'].get(o)
  out['refund_candidates'].append({'order':o,'unit':rw.get('unit'),'sku':rw.get('sku'),'buyer':rw.get('buyer'),'broken_seq':rw.get('seq'),'h':rw.get('h'),'settle_amount':orig})
 for rc in out['refund_candidates']:
  if isinstance(rc.get('settle_amount'),(int,float)):seen_o.add(rc['settle_amount'])
 out['refund_candidates']=out['refund_candidates'][-30:]
 out['broken_ours']=out['broken_ours'][-30:]
 out['settle_amounts']=sorted(seen_o)
 out['settle_order_count']=len(out['settle_by_order'])
 out['settle_by_order']={}
 out['counts']={'match':len(out['match']),'broken_ours':len(out['broken_ours']),'candidates':len(out['refund_candidates'])}
 try:open('data/order_lookup_last.json','w',encoding='utf8').write(json.dumps(out,ensure_ascii=False))
 except Exception:pass
 return out
