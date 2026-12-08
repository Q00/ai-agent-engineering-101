import httpx

def run(args,kit):
 base=kit.market.rstrip('/'); wallet=str(kit.address('shop')).lower(); out=[]; joins=[]; matched=0; after=0; pages=0
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values():yield from walk(v)
  elif isinstance(x,list):
   for v in x:yield from walk(v)
 with httpx.Client(timeout=25) as c:
  while pages<250:
   r=c.get(base+'/api/ledger',params={'after':after});r.raise_for_status();b=r.json(); batch=b if isinstance(b,list) else next((b[k] for k in ('entries','ledger','items','results') if isinstance(b,dict) and isinstance(b.get(k),list)),[])
   if not batch:break
   fresh=[]
   for e in batch:
    if not isinstance(e,dict):continue
    fresh.append(e); kind=str(e.get('kind',e.get('type',''))).lower()
    # Catch wallet values in any string field, including nonstandard schemas.
    blob=str(e).lower()
    if wallet in blob:
     matched+=1
     if len(out)<12:out.append(e)
    if 'join' in kind and len(joins)<20:joins.append(e)
   nums=[int(e['seq']) for e in fresh if str(e.get('seq','')).isdigit()]
   if not nums:break
   n=max(nums)
   if n<=after:break
   after=n;pages+=1
   if len(batch)<200:break
 return {'wallet':wallet,'pages':pages,'scanned_through_seq':after,'wallet_text_matches':matched,'wallet_samples':out,'join_samples':joins}
