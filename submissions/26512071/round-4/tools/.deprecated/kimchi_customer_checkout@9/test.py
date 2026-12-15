import os,tempfile,time,httpx,json
class R:
 def __init__(self,x):self.status_code=200;self.x=x
 def json(self):return self.x
class K:
 testing=False;market='m';name='kimchyoungman';shop_url='http://shop'
 def __init__(self):self.signed=[]
 def token(self,r):return 't'
 def sign_jwt(self,p,r):self.signed.append(dict(p));return 'JWT'
def test(run,kit):
 assert run({},kit)['reason']=='testing_not_allowed'
 root='evaluation/sales-readiness/kimchi-checkout-fixtures';os.makedirs(root,exist_ok=True);base=os.getcwd();original=httpx.get
 with tempfile.TemporaryDirectory(dir=root) as d:
  os.chdir(d)
  try:
   now=int(time.time());good={'unit':'u1','sku':'G02f9f99c','grade':'A','expires_at':now+7200,'cert':{'cert':{'unit':'u1','sku':'G02f9f99c','shop':'kimchyoungman'},'sig':'s'}}
   def feed():
    q=[R({'units':[good]}),R([{'sku':'G02f9f99c','list_price':14500}])];httpx.get=lambda *a,**kw:q.pop(0)
   k=K();a={'task_id':'t1','data':{'sku':'G02f9f99c','qty':1,'price':14500,'claim':'A','grade':'A','private':False}};feed();assert run(a,k)['state']=='completed';assert k.signed[0]['private'] is True
   with open('kimchi_checkout_state_v1.json') as f:st=json.load(f)
   assert st['reservations']['t1']['payload']['private'] is True
   feed();assert run(a,k)['data']['checkout_jwt']=='JWT';assert len(k.signed)==1
   st['reservations']['t1']['payload'].pop('private');st['reservations']['t1']['jwt']='OLD'
   with open('kimchi_checkout_state_v1.json','w') as f:json.dump(st,f)
   before=open('kimchi_checkout_state_v1.json','rb').read();feed();assert run(a,k)['data']['checkout_jwt']=='OLD';assert len(k.signed)==1;assert open('kimchi_checkout_state_v1.json','rb').read()==before
   b=dict(a);b['task_id']='badbool';b['data']=dict(a['data'],qty=True);assert run(b,k)['state']=='rejected'
  finally:os.chdir(base);httpx.get=original