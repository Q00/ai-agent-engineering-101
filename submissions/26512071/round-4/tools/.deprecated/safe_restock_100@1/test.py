import tempfile,os,types
class R:
 def __init__(s,c,b):s.status_code=c;s.b=b
 def json(s):return s.b
class K:
 testing=False;market='https://market.ourolabs.ai'
 def token(s,r):return't'
 def pay(s,*a,**z):raise AssertionError('pay')
def test(run,kit):
 d=tempfile.mkdtemp();os.chdir(d);os.mkdir('restock_records'); calls=[]
 def get(u,**z):return R(200,{'units':[{'sku':'Ge7c7a1f6'}]} if u.endswith('inventory') else {'credit_wei':10**18})
 def post(u,**z):return R(402,{'total':1,'goods':1,'storage':0,'quote_id':'q','units':[{'sku':'Gee21123c','kind':'goods','expires_at':None}],'pay':{'wei':'1000000000000000000','to':'0x'+'1'*40,'data':'0x'}})
 old=run.__globals__['httpx'];run.__globals__['httpx']=types.SimpleNamespace(get=get,post=post)
 try:
  b={'sku':'Ge7c7a1f6','qty':1,'execute':True,'mandate_id':'recurring-procurement-100-v1','max_tokrw':100,'go':True,'expected_resale_credits':100,'gas_reserve_credits':0,'prior_settlement':None};assert run(b,K())['reason']=='stock_held'
  def empty(u,**z):return R(200,{'units':[]} if u.endswith('inventory') else {'credit_wei':10**18})
  run.__globals__['httpx'].get=empty
  def bad(u,**z):return R(402,{'total':2,'goods':1,'storage':0,'quote_id':'q','units':[{'sku':'Gee21123c','kind':'goods','expires_at':None}],'pay':{'wei':'2000000000000000000','to':'0x'+'1'*40,'data':'0x'}})
  run.__globals__['httpx'].post=bad;assert run(dict(b,sku='Gee21123c'),K())['reason']=='fee_mismatch'
  run.__globals__['httpx'].post=lambda u,**z:R(402,{'total':1,'goods':1,'storage':0,'quote_id':'q','units':[{'sku':'Gee21123c','kind':'goods','expires_at':None}],'pay':{'wei':'1','to':'0x'+'1'*40,'data':'0x'}});assert run(dict(b,sku='Gee21123c'),K())['reason']=='currency_mismatch'
  run.__globals__['httpx'].post=lambda u,**z:R(409,{'closed':True});assert run(dict(b,sku='Gee21123c'),K())['status']=='CLOSED'
  run.__globals__['httpx'].post=post;assert run(dict(b,sku='Gee21123c',expected_resale_credits=1),K())['reason']=='nonpositive_expected_net'
 finally:run.__globals__['httpx']=old
 return True
