import os,json,time,httpx,datetime

def run(args,kit):
 sku='G0746760c'; base=kit.market.rstrip('/'); c=httpx.Client(timeout=25,headers={'authorization':'Bearer '+kit.token('shop')}); after=0; hits=[]
 urls=set(json.load(open('logs/sales_summary.json')).get('historical_shop_urls',[])); urls.add(kit.name)
 for _ in range(300):
  r=c.get(base+'/api/ledger',params={'after':after});r.raise_for_status(); b=r.json(); b=b if isinstance(b,list) else next((b[k] for k in ('entries','ledger','items','results') if isinstance(b.get(k),list)),[])
  if not b:break
  for e in b:
   s=json.dumps(e,ensure_ascii=False)
   if sku in s and any(u in s for u in urls):hits.append(e)
  n=max([int(x['seq']) for x in b if str(x.get('seq','')).isdigit()] or [after]);
  if n<=after:break
  after=n
  if len(b)<200:break
 local=[]
 for root,ds,fs in os.walk('logs'):
  for f in fs:
   p=os.path.join(root,f)
   if not f.endswith(('.json','.jsonl','.log','.txt')) or os.path.getsize(p)>30000000:continue
   try:
    with open(p,encoding='utf8') as h:
     for line in h:
      if sku in line and ('supply' in line.lower() or 'purchase' in line.lower() or 'storage' in line.lower()):local.append({'file':p,'line':line[:4000]})
   except (OSError,UnicodeError):pass
 return {'ledger_hits':hits[-30:],'local_hits':local[-30:],'last_seq':after}
