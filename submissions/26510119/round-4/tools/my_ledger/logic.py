import httpx,json
def run(args,kit):
 q=args.get('query','').lower(); after=0; out=[]; pages=0
 with httpx.Client(timeout=30) as c:
  while pages<300:
   r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); rows=r.json(); pages+=1
   if not rows: break
   for row in rows:
    s=json.dumps(row,ensure_ascii=False).lower()
    if (kit.name.lower() in s or kit.address('shop').lower() in s) and (not q or q in s): out.append(row)
   new=rows[-1]['seq']
   if new<=after: break
   after=new
 return {'count':len(out),'rows':out[-100:],'pages':pages,'last_seq':after}
