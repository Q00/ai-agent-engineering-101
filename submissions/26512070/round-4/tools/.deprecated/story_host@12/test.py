import uuid,time

def test(run,kit):
 class Witness:
  def __init__(self,k):self.k=k;self.calls=[]
  def __getattr__(self,n):return getattr(self.k,n)
  def sign(self,obj,role):
   self.calls.append((obj.copy(),role));return self.k.sign(obj,role)
 w=Witness(kit);u='test-'+uuid.uuid4().hex;task='task-'+u
 inv={'units':[{'unit':u,'sku':'G0746760c','kind':'food','grade':'B','expires_at':int(time.time())+86400,'cost':1000}]}
 a={'data':{'sku':'G0746760c'},'task_id':task,'_inventory':inv}
 r=run(a,w);d=r['data'];core={'shop':kit.name,'item':'G0746760c','price':1500,'task':task}
 assert r['state']=='completed' and not r['reply'].endswith('?') and '유닉스' not in r['reply']
 assert w.calls==[(core,'shop')]
 assert d['sig_seller'] and d['unit']==u and d['claim']=='B' and d['private'] is True and d['warranty_hours']==0 and 'checkout_jwt' not in d
 again=run({'task_id':task,'_inventory':inv},w)
 assert again['state']=='completed' and again['data']==d
 other=run(dict(a,task_id=task+'-other'),w)
 assert 'data' not in other
 gone=run({'task_id':task,'_inventory':{'units':[]}},w)
 assert 'data' not in gone
