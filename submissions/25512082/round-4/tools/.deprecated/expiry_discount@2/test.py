import copy

def test(run,kit):
 n=run.__globals__;now=1800000000;u='u1';sku='s1';a={'mode':'issue','unit':u,'sku':sku,'grade':'B','price':7000,'budget':7000,'quantity':1,'confirmed':True}
 files={'expiry-general-policy.json':copy.deepcopy(n['POLICY']),'expiry-general-evidence.json':{'schema_version':1,'units':{u:{'sku':sku,'kind':'food','cost_credits':10000,'gas_milli':0,'supply_ledger':1,'tx_hash':'0x'+'1'*64,'expires_at':now+7200,'base_price':10000}}},'expiry-general-loss.json':{'schema_version':1,'entries':{}},'offers.json':{},'offers.archive.json':{},'card.json':{'products':[{'unit':u,'sku':sku,'grade':'B','price':7000,'quantity':1}]}}
 inv={'units':[{'unit':u,'sku':sku,'grade':'B','kind':'food','cost':10000,'expires_at':now+7200,'cert':'c'}]};chain={'market_fee_bps':0,'network_fee_credits':0};locked=[False];fail=[None]
 class L:
  def __enter__(self):assert not locked[0];locked[0]=True
  def __exit__(self,*x):locked[0]=False
 def read(p):assert locked[0];return copy.deepcopy(files[p])
 def write(p,v):
  assert locked[0]
  if fail[0]==p:raise RuntimeError('failure')
  files[p]=copy.deepcopy(v)
 def fetch(k,p,auth):assert locked[0] and auth;return copy.deepcopy(chain if p=='/api/chain' else inv)
 def go(x):return n['execute'](x,kit,read,write,fetch,L,now)
 r=go(dict(a,mode='preview'));assert r['loss_milli']==3000000 and not files['offers.json']
 r=go(a);assert r.get('checkout_jwt') and files['offers.json'][u]==now and files['expiry-general-loss.json']['entries'][u]['status']=='issued'
 assert 'error' in go(a)
 files['offers.json']={};files['expiry-general-loss.json']['entries']={};files['expiry-general-policy.json']['enabled']=False;assert 'error' in go(a);files['expiry-general-policy.json']['enabled']=True
 assert go(dict(a,mode='preview',price=6000))['loss_milli']==4000000
 assert 'error' in go(dict(a,mode='preview',price=5999))
 files['expiry-general-loss.json']['entries']={'x':{'status':'pending','loss_milli':5000000,'sku':'x','price':1}};assert go(dict(a,mode='preview'))['total_after_milli']==8000000
 files['expiry-general-loss.json']['entries']['x']['loss_milli']+=1;assert 'error' in go(dict(a,mode='preview'))
 files['expiry-general-loss.json']['entries']={};inv['units'][0]['expires_at']=now+3600;files['expiry-general-evidence.json']['units'][u]['expires_at']=now+3600;assert 'error' in go(a)
 inv['units'][0]['expires_at']=now+7200;files['expiry-general-evidence.json']['units'][u]['expires_at']=now+7200
 fail[0]='offers.json';assert 'error' in go(a);assert files['expiry-general-loss.json']['entries'][u]['status']=='pending';fail[0]=None;assert 'error' in go(a)
 files['offers.json']={};files['expiry-general-loss.json']['entries']={}
 inv['units'][0]['expires_at']=float(now+7200);assert go(dict(a,mode='preview')).get('ok')
 for x in (True,float(now+7200)+0.5,float('nan')):
  inv['units'][0]['expires_at']=x;assert 'error' in go(dict(a,mode='preview'))
 inv['units'][0]['expires_at']=float(now+7200)
 def expired():return now+3600
 assert 'error' in n['execute'](dict(a,mode='preview'),kit,read,write,fetch,L,expired)
 times=iter([now,now,now,now+3600])
 r=n['execute'](a,kit,read,write,fetch,L,lambda:next(times));assert r.get('detail')=='cutoff' and 'checkout_jwt' not in r
