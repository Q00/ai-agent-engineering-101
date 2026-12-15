import types,sys

def test(run,kit):
 b=types.ModuleType('shop'); n=types.ModuleType('shop.negotiation_bridge')
 n.local_direct_market=lambda x:x
 n.local_direct_offer=lambda x:{'reply':'제안','data':{'type':'shop_offer','offer_id':'o1'},'state':'completed'}
 n.local_direct_accept=lambda x,cb:{'reply':'checkout','data':{'jwt':cb({'offer_id':x['prior_offer_id']})},'state':'completed'}
 b.negotiation_bridge=n;sys.modules['shop']=b;sys.modules['shop.negotiation_bridge']=n
 class K:
  testing=True;market='https://market.ourolabs.ai';name='s';shop_url='u'
  def token(self,r):return'x'
  def sign_jwt(self,p,role='shop'):return'jwt'
 k=K()
 assert run({'text':'상품 가격 알려줘','task_id':'t','data':{},'history':[]},k)['state']=='completed'
 h=[{'data':{'type':'shop_offer','offer_id':'o1'}}]
 assert run({'text':'구매할게요','task_id':'t','data':{},'history':h},k)['state']=='completed'
