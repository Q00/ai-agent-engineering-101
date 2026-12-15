import os,json,time,tempfile,shutil,httpx
class R:
 status_code=200
 def __init__(self,x):self.x=x
 def json(self):return self.x
class K:
 testing=False;market='m';name='kimchyoungman';shop_url='https://shop'
 def __init__(self):self.signed=[]
 def token(self,r):return 't'
 def sign_jwt(self,p,r):self.signed.append(p.copy());return 'jwt'
def test(run,kit):
 root='evaluation/sales-readiness/kimchi-checkout-fixtures';os.makedirs(root,exist_ok=True)
 source=os.path.abspath('evaluation/price-and-demand-claude/frozen-checkout-v9.py');base=os.getcwd();old=httpx.get
 with tempfile.TemporaryDirectory(dir=root) as t:
  t=os.path.abspath(t);os.chdir(t)
  try:
   os.makedirs('evaluation/price-and-demand-claude');shutil.copyfile(source,'evaluation/price-and-demand-claude/frozen-checkout-v9.py')
   unit={'unit':'u1','sku':'G02f9f99c','grade':'A','expires_at':time.time()+7200,'cert':{'cert':{'unit':'u1','sku':'G02f9f99c','shop':'kimchyoungman'},'sig':'s'}}
   httpx.get=lambda url,**kw:R({'units':[unit]} if url.endswith('/api/inventory') else [{'sku':'G02f9f99c','list_price':14500}])
   k=K();a={'task_id':'t','data':{'sku':'G02f9f99c'}}
   assert run(a,k)['state']=='rejected'
   with open('kimchi_price_policy.json','w') as f:f.write('{')
   assert run(a,k)['state']=='rejected'
   with open('kimchi_price_policy.json','w') as f:json.dump({'schema':'kimchi-price-policy-v1','sku':'G02f9f99c','currency':'credits','price':7500,'owner_request':'owner'},f)
   assert run(a,k)['state']=='completed' and k.signed[0]['price']==7500 and k.signed[0]['private'] is True
   assert run(a,k)['data']['checkout_jwt']=='jwt' and len(k.signed)==1
  finally: httpx.get=old;os.chdir(base)
