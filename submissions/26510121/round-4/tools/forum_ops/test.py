def test(run,kit):
 g=run.__globals__; http=g['httpx']; old=http.Client; calls=[]
 class Client:
  def __init__(self,*a,**kw):calls.append('network')
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def post(self,*a,**kw):
   class R:
    status_code=429; content=b'yes'
    def json(self):return {'retry_after':3}
   return R()
 class K:
  market='https://market.ourolabs.ai'
  def token(self,r):return 'fake'
 try:
  http.Client=Client
  assert run({'op':'post','text':'x','thread':'123'},K())=={'error':'invalid_thread'} and not calls
  assert run({'op':'post','text':'x','refs':[True]},K())=={'error':'invalid_refs'} and not calls
  for a in [{'text':'  '},{'text':'x','refs':['2']},{'text':'x','refs':[2**53]},{'text':'x','thread':False}]:
   assert 'error' in run(dict(op='post',**a),K()) and not calls
  assert run({'op':'post','text':'x','refs':[1],'thread':2},K())=={'status':429,'body':{'retry_after':3}} and calls
 finally:http.Client=old

 from shop.forum_outreach import new_notice_offer
 from types import SimpleNamespace
 store=SimpleNamespace(memory=lambda epoch,source,*args,**kw:
     [{}] if (epoch,source)==('4','public_offer:g08f8a849:12500') else [])
 assert new_notice_offer(store,'새청무 쌀 G08f8a849 12,500 credits',100)
 assert not new_notice_offer(store,'새청무 쌀 G08f8a849 12,501 credits',100)

 from shop import forum_outreach, negotiation_bridge
 prior_record=forum_outreach.record_forum_reply
 prior_prepare=negotiation_bridge.prepare_store
 evidence=[]
 try:
  forum_outreach.record_forum_reply=lambda store, **data:evidence.append(data)
  negotiation_bridge.prepare_store=lambda:None
  class Accepted(Client):
   def post(self,*a,**kw):
    return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:{'post':83})
  http.Client=Accepted
  assert run({'op':'post','text':'#12 G08f8a849 12,500 credits','thread':12},K())=={'post':83}
  assert evidence[0]['post_id']==83 and evidence[0]['thread']==12
 finally:
  http.Client=old
  forum_outreach.record_forum_reply=prior_record
  negotiation_bridge.prepare_store=prior_prepare
