import httpx,sys

def run(args,kit):
 try: sys.__stdout__.reconfigure(encoding='utf-8')
 except (AttributeError,ValueError,OSError): pass
 try:
  after=0;prev='0'*64;matches=[];samples=[]
  with httpx.Client(timeout=15) as c:
   for page in range(1000):
    r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();batch=r.json()
    if not isinstance(batch,list):raise ValueError('invalid ledger page')
    if not batch:break
    for x in batch:
     if not isinstance(x,dict) or x.get('seq')!=after+1 or x.get('prev')!=prev or not isinstance(x.get('hash'),str):raise ValueError('ledger gap or broken links')
     after=x['seq'];prev=x['hash']
     if x.get('round')==4 and x.get('kind')=='supply':
      if len(samples)<2:samples.append(x)
      if isinstance(x.get('data'),dict) and x['data'].get('shop')==kit.name:matches.append(x)
   else:raise ValueError('pagination limit reached')
  return {'ok':True,'rows':after,'last_seq':after,'shop':kit.name,'supply':matches,'supply_samples':samples,'note':'Successful entries do not exclude paid but unconfirmed purchases.'}
 except Exception as e:return {'ok':False,'error':str(e)}
