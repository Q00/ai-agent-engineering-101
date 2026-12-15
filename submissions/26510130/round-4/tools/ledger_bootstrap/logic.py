import json,httpx

def run(args,kit):
 entries=[]; after=0
 with httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
  while True:
   r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); page=r.json()
   if not isinstance(page,list): raise ValueError('ledger format')
   entries.extend(page)
   if len(page)<500: break
   nextseq=page[-1]['seq']
   if nextseq<=after: raise ValueError('ledger did not advance')
   after=nextseq
 urls={kit.shop_url.rstrip('/')}
 for e in entries:
  d=e.get('data') or {}
  if e.get('round')==4 and e.get('kind')=='join' and d.get('role')=='shop' and (d.get('name')=='kingsssik' or str(d.get('pubkey','')).lower()==kit.address('shop').lower()): urls.add(str(d.get('url') or '').rstrip('/'))
 urls.discard(''); buyers={}
 for e in entries:
  d=e.get('data') or {}
  if e.get('round')==4 and e.get('kind')=='settle' and str(d.get('shop') or '').rstrip('/') in urls and d.get('buyer'):
   buyers.setdefault(d['buyer'],{})[str(e.get('seq'))]={'name':d.get('name') or d.get('sku') or d.get('item'),'ts':e.get('ts',0)}
 for path,obj in [('our_urls.json',sorted(urls)),('buyers.json',buyers)]:
  with open(path,'w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False)
 return {'entries':len(entries),'urls':len(urls),'buyers':len(buyers),'last_seq':entries[-1]['seq'] if entries else 0}
