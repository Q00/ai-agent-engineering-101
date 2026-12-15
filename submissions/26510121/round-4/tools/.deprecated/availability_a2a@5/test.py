import types,sys
def test(run,kit):
 b=types.ModuleType('shop'); n=types.ModuleType('shop.negotiation_bridge')
 n.local_direct_offer=lambda x:{'reply':'제안','data':{'offer_id':'o1'},'state':'completed'}
 n.local_direct_accept=lambda x,cb:{'reply':'checkout','data':cb({'offer_id':x['prior_offer_id']}),'state':'completed'}
 b.negotiation_bridge=n;sys.modules['shop']=b;sys.modules['shop.negotiation_bridge']=n
 class K:
  testing=True;market='https://market.ourolabs.ai';name='s';shop_url='u'
  def token(self,r):return'x'
  def address(self,r):return'0x1'
  def sign_jwt(self,p,role='shop'):return'jwt'
 k=K();assert run({'text':'가격','task_id':'t','data':{}},k)['state']=='completed';assert run({'text':'구매할게요','task_id':'t','data':{'session':'t','offer_id':'o1','task_id':'t'}},k)['state']=='completed';assert run({'text':'구매할게요','task_id':'x','data':{'session':'t','offer_id':'o1','task_id':'x'}},k)['state']=='input_required'
