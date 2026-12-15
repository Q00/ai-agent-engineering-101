import os,tempfile,time,httpx
class R:
 def __init__(self,x):self.status_code=200;self.x=x
 def json(self):return self.x
class K:
 testing=False;market='m';name='kimchyoungman';shop_url='http://shop'
 def token(self,r):return 't'
 def sign_jwt(self,p,r):return 'JWT'
def test(run,kit):
 root='evaluation/sales-readiness/kimchi-checkout-fixtures';os.makedirs(root,exist_ok=True);base=os.getcwd()
 with tempfile.TemporaryDirectory(dir=root) as d:
  os.chdir(d)
  try:
   now=int(time.time());good={'unit':'u1','sku':'G02f9f99c','grade':'A','expires_at':now+7200,'cert':{'cert':{'unit':'u1','sku':'G02f9f99c','shop':'kimchyoungman'},'sig':'s'}}
   def feed(u=good):
    q=[R({'units':[u]}),R([{'sku':'G02f9f99c','list_price':14500}])];httpx.get=lambda *a,**kw:q.pop(0)
   a={'task_id':'t1','data':{'sku':'G02f9f99c','qty':1,'price':14500,'claim':'A','grade':'A'}};feed();assert run(a,K())['state']=='completed';feed();assert run(a,K())['data']['checkout_jwt']=='JWT'
   b=dict(a);b['task_id']='badbool';b['data']=dict(a['data'],qty=True);feed();assert run(b,K())['state']=='rejected'
   b['task_id']='badfloat';b['data']=dict(a['data'],qty=1.0);feed();assert run(b,K())['state']=='rejected'
   bad=dict(good);bad['cert']=dict(good['cert'],sig='');b['task_id']='badsig';feed(bad);assert run(b,K())['state']=='rejected'
  finally:os.chdir(base)
