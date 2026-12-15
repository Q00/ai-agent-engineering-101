import threading,time
class Resp:
 def raise_for_status(self): pass
 def json(self): return {'units':[{'unit':'u1','sku':'G1','name':'계란','grade':'A','cost':100,'expires_at':time.time()+999},{'unit':'u2','sku':'G2','name':'요거트','grade':'B','cost':100,'expires_at':time.time()+999}]}
class K:
 market='https://market.ourolabs.ai'; name='온종일마트'; shop_url='x'; testing=True
 def token(self,r): return 't'
 def sign_jwt(self,p,r): return 'jwt-'+p['unit']
def test(run,kit):
 g=run.__globals__; old=(g['httpx'].get,g['_load'],g['_save'],g['_lock']); state={}; lock=threading.Lock()
 g['httpx'].get=lambda *a,**k:Resp(); g['_load']=lambda:dict(state); g['_save']=lambda x:state.clear() or state.update(x); g['_lock']=lambda:lock
 try:
  a=run({'data':{'unit':'u1'},'task_id':'a'},K()); b=run({'data':{'unit':'u1'},'task_id':'b'},K()); c=run({'data':{'unit':'u2'},'task_id':'c'},K()); d=run({'data':{'unit':'u1'},'task_id':'a'},K())
  state['old']={'unit':'gone','until':0,'task_id':'old','status':'pending','payload':{}}
  e=run({'data':{'unit':'u1'},'task_id':'old'},K())
  assert a['state']=='completed' and b['state']=='completed' and c['state']=='completed' and d['data']['checkout_jwt']==a['data']['checkout_jwt'] and e['state']=='input_required'
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:
  g['httpx'].get,g['_load'],g['_save'],g['_lock']=old
