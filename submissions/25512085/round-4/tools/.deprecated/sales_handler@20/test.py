import threading,time
class Resp:
 def raise_for_status(self):pass
 def json(self):return {'units':[{'unit':'u1','sku':'G1','name':'계란','grade':'A','cost':100,'expires_at':time.time()+999},{'unit':'u2','sku':'G2','name':'요거트','grade':'B','cost':100,'expires_at':time.time()+999},{'unit':'u3','sku':'G3','name':'빵','grade':'A','cost':100,'expires_at':time.time()+999}]}
class K:
 market='https://market.ourolabs.ai';name='온종일마트';shop_url='x';testing=True
 def token(self,r):return 't'
 def sign_jwt(self,p,r):return 'jwt-'+p['unit']+'-'+p['task']
def test(run,kit):
 g=run.__globals__;old=(g['httpx'].get,g['_load'],g['_save']);state={}
 g['httpx'].get=lambda *a,**k:Resp();g['_load']=lambda:dict(state);g['_save']=lambda x:state.clear() or state.update(x)
 try:
  out=[];ts=[threading.Thread(target=lambda t:out.append(run({'data':{'unit':'u1'},'task_id':t},K())),args=(t,)) for t in ('a','b')];[t.start() for t in ts];[t.join() for t in ts]
  winner=next(x for x in out if x.get('data'));loser=next(x for x in out if not x.get('data'));independent=run({'data':{'unit':'u2'},'task_id':'c'},K());retry=run({'data':{'unit':'u1'},'task_id':'a'},K())
  state.clear();state['expired']={'unit':'u3','until':0,'task_id':'old','status':'pending'};freed=run({'data':{'unit':'u3'},'task_id':'fresh'},K())
  state.clear();state['wait']={'unit':'u3','until':0,'task_id':'wait','status':'settlement_pending'};pending=run({'data':{'unit':'u3'},'task_id':'wait'},K())
  assert winner.get('data') and loser['state']=='completed' and independent.get('data') and retry.get('data',{}).get('checkout_jwt')==winner['data']['checkout_jwt'] and freed.get('data') and pending['state']=='input_required'
  return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
 finally:g['httpx'].get,g['_load'],g['_save']=old
