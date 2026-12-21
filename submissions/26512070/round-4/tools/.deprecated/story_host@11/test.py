import uuid,time

def test(run,kit):
 class Witness:
  def __init__(self,k):self.k=k;self.calls=[]
  def __getattr__(self,n):return getattr(self.k,n)
  def sign(self,obj,role):
   self.calls.append((obj.copy(),role,self.k.canon(obj)))
   return self.k.sign(obj,role)
 w=Witness(kit);u='test-'+uuid.uuid4().hex;task='task-'+u
 inv={'units':[{'unit':u,'sku':'G0746760c','kind':'food','grade':'B','expires_at':int(time.time())+86400,'cost':1000}]}
 a={'data':{'sku':'G0746760c'},'task_id':task,'_inventory':inv}
 r=run(a,w);d=r['data'];core={'shop':kit.name,'item':'G0746760c','price':1500,'task':task}
 assert w.calls==[(core,'shop',kit.canon(core))]
 assert d['sig_seller'] and d['unit']==u and d['claim']=='B' and d['private'] is True and d['warranty_hours']==0
 assert 'checkout_jwt' not in d
 r2=run(dict(a,task_id=task+'-other'),w)
 assert 'data' not in r2 and len(w.calls)==1
