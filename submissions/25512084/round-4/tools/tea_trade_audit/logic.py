import json,datetime,httpx

def run(args,kit):
 sku='G0746760c'; c=httpx.Client(timeout=25,headers={'authorization':'Bearer '+kit.token('shop')});after=0;hits=[];urls=set(json.load(open('logs/sales_summary.json')).get('historical_shop_urls',[]));urls.add(kit.name);now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)));start=now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
 for _ in range(300):
  r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after});r.raise_for_status();b=r.json();b=b if isinstance(b,list) else next((b[k] for k in ('entries','ledger','items','results') if isinstance(b.get(k),list)),[])
  if not b:break
  for e in b:
   s=json.dumps(e,ensure_ascii=False)
   if e.get('ts',0)>=start and sku in s and any(u in s for u in urls):hits.append(e)
  n=max([int(x['seq']) for x in b if str(x.get('seq','')).isdigit()] or [after])
  if n<=after:break
  after=n
  if len(b)<200:break
 facts=c.get(kit.market.rstrip('/')+'/api/chain').json(); receipts=[]
 for e in hits:
  if e.get('kind')!='supply':continue
  tx=e.get('data',{}).get('tx_hash');r=httpx.post(facts['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionReceipt','params':[tx]},timeout=25);r.raise_for_status();v=r.json().get('result');gas=None
  if isinstance(v,dict) and v.get('gasUsed') and v.get('effectiveGasPrice'):gas=int(v['gasUsed'],16)*int(v['effectiveGasPrice'],16)
  receipts.append({'tx':tx,'receipt':v,'gas_wei':gas,'credit_wei':facts['credit_wei']})
 return {'kst_day':now.date().isoformat(),'hits':hits,'receipts':receipts,'last_seq':after}
