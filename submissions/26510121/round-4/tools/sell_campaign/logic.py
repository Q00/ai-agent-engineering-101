def run(args,kit):
 import sys,time,json,os,tempfile
 from pathlib import Path
 sys.dont_write_bytecode=True; sys.path.insert(0,str(Path.cwd()))
 import httpx
 from shop.negotiation_bridge import local_conversion_campaign,local_competitive_campaign
 mode=args.get('mode')
 if mode not in ('competitive','conversion'): raise ValueError('explicit mode required')
 with httpx.Client(base_url=kit.market,timeout=20) as c:
  def get(path,headers=None,**kwargs):
   r=c.get(path,headers=headers or {'Accept':'application/json'},**kwargs); r.raise_for_status(); return r.json()
  if mode=='conversion':
   inventory=get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}); observed_at=int(time.time()); chain=get('/api/chain')
   return local_conversion_campaign({'inventory':inventory,'chain':chain,'observed_at':observed_at,'now':int(time.time()),'sku':args['sku'],'card_url':kit.shop_url.rstrip('/')+'/.well-known/agent-card.json'})
  from shop.competition import update_trade_evidence
  p=Path('.runtime/negotiation/competitive-ledger.json')
  if kit.testing: cache={}
  else:
   p.parent.mkdir(parents=True,exist_ok=True)
   cache=json.loads(p.read_text()) if p.exists() else {}
  def fetch(path,*a,**kw):
   if a: kw['params']=a[0]
   return get(path,**kw)
  result=update_trade_evidence(fetch,cache,own_shop=kit.name,now=int(time.time()))
  if isinstance(result,dict) and 'sales' in result and 'supply' in result: cache=result
  if not kit.testing:
   fd,tmp=tempfile.mkstemp(dir=str(p.parent),prefix='.competitive-',suffix='.tmp')
   try:
    with os.fdopen(fd,'w') as f: json.dump(cache,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,p)
   finally:
    if os.path.exists(tmp): os.unlink(tmp)
  shops=get('/api/shops'); posts=get('/api/forum?limit=100'); chain=get('/api/chain')
  inventory=get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}); observed_at=int(time.time())
  return local_competitive_campaign({'shop':kit.name,'card_url':kit.shop_url.rstrip('/')+'/.well-known/agent-card.json','inventory':inventory,'chain':chain,'observed_at':observed_at,'now':int(time.time()),'ledger':cache['sales'],'supply_ledger':cache['supply'],'shops':shops,'posts':posts,'sku':args.get('sku'),'activate':args.get('activate') is True})
