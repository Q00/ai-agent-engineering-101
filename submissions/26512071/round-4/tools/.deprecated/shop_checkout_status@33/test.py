import time
class R:
 status_code=200
 def __init__(s,x): s.x=x
 def json(s): return s.x
class K:
 testing=False
 market='http://x'
 def token(s,r): return 't'
def test(run,kit):
 assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},type('T',(),{'testing':True})())['testing']
 import logic
 old=logic.httpx.get; now=time.time()
 def get(url,headers,timeout):
  if url.endswith('/api/inventory'): return R({'units':[{'sku':'G02f9f99c','expires_at':now+3600.0,'grade':'B','list_price':14500}]})
  return R({'products':[{'sku':'G02f9f99c','name':'총각김치'}]})
 logic.httpx.get=get
 out=run({'text':'김치 가격정보만','data':{'sku':'G02f9f99c'},'task_id':'x'},K())
 assert out['stock']==1 and out['remaining_hours']>0 and out['data']['stock']==1
 assert not logic.future(True) and not logic.future('x')
 logic.httpx.get=old