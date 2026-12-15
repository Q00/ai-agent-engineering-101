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

 # The approved quote must be tied to the exact unit, grade, price and expiry.
 milk,sku,grade,price,exp=n['MILK_EXCEPTION']
 now=exp-7200
 evidence={'sku':sku,'kind':'food','cost_credits':14580,'gas_milli':205254,
           'supply_ledger':27536,'tx_hash':'0x49590cbe63b99f988f4caf206e0b47c7b2ee525f458b5a034a50c9d6cec99ee3','expires_at':exp,'base_price':15147}
 files['expiry-general-evidence.json']['units']={milk:evidence}
 inv['units']=[{'unit':milk,'sku':sku,'grade':grade,'kind':'food','cost':14580,'expires_at':exp,'cert':'c'}]
 files['offers.json']={}
 files['expiry-general-loss.json']['entries']={'other':{'status':'issued','loss_milli':8000000,'sku':'other','price':1}}
 card={'unit':milk,'sku':sku,'grade':grade,'price':price,'quantity':1}
 files['card.json']={'products':[card]}
 chain.update(market_fee_bps=100,network_fee_credits=420)
 buy={'mode':'issue','unit':milk,'sku':sku,'grade':grade,'price':price,'budget':price,'quantity':1,'confirmed':True}
 preview=dict(buy,mode='preview')
 result=go(preview)
 assert result['loss_milli']==7570254 and result['recovery_credits']==7215 and result['total_after_milli']==8000000
 assert 'error' in go(dict(preview,price=7499))
 chain['network_fee_credits']=422
 assert 'error' in go(preview)
 chain['network_fee_credits']=420
 evidence['expires_at']=exp+1
 inv['units'][0]['expires_at']=exp+1
 assert 'error' in go(preview)
 evidence['expires_at']=inv['units'][0]['expires_at']=exp
 assert 'error' in n['execute'](preview,kit,read,write,fetch,L,exp-3600)
 files['offers.json'][milk]=now
 assert 'error' in go(preview)
 del files['offers.json'][milk]
 assert 'error' in go(dict(buy,budget=7499))
 card['price']=14939
 assert 'error' in go(buy)
 card['price']=price
 issued=go(buy)
 assert issued.get('checkout_jwt') and issued['payload']['price']==7500
 assert issued['payload']['unit']==milk and files['offers.json'][milk]==now
 assert 'error' in go(buy)
