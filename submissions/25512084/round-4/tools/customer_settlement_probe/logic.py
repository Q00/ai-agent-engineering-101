import httpx

def run(args,kit):
 c=httpx.Client(timeout=25); base=kit.market.rstrip('/'); after=0; entries=[]
 for _ in range(400):
  r=c.get(base+'/api/ledger',params={'after':after}); r.raise_for_status(); x=r.json(); b=x if isinstance(x,list) else next((x[k] for k in ('entries','ledger','items','results') if isinstance(x.get(k),list)),[])
  if not b: break
  entries.extend(b); n=max(int(e['seq']) for e in b if 'seq' in e)
  if n<=after: break
  after=n
  if len(b)<200: break
 wallet=kit.address('shop').lower(); urls={kit.shop_url.rstrip('/')}
 for e in entries:
  d=e.get('data',{})
  if e.get('kind')=='join' and str(d.get('pubkey','')).lower()==wallet and d.get('url'): urls.add(d['url'].rstrip('/'))
 sales=[e for e in entries if 'settle' in str(e.get('kind','')).lower() and str(e.get('data',{}).get('shop','')).rstrip('/') in urls]
 return {'scanned':len(entries),'last_seq':after,'shop_urls':len(urls),'sales_count':len(sales),'samples':sales[-5:]}
