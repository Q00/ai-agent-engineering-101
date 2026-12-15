import time
class R:
    status_code=200
    def __init__(self,x): self.x=x
    def json(self): return self.x
class K:
    testing=False; market='http://x'
    def token(self,r): return 't'
def test(run,kit):
    assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},type('T',(),{'testing':True})())['testing']
    import logic
    old=logic.httpx.get
    now=int(time.time())
    def get(url,headers,timeout):
        if url.endswith('/api/inventory'): return R({'units':[{'sku':'G02f9f99c','expires_at':now+3600,'grade':'B','list_price':14500}]})
        return R({'products':[{'sku':'G02f9f99c','name':'총각김치'}]})
    logic.httpx.get=get
    out=run({'text':'G02f9f99c 가격정보만 구매아님','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'x'},K())
    assert out['state']=='completed' and out['stock']==1 and out['grade']=='B' and out['remaining_hours']>0 and out['data']['stock']==1
    def expired(url,headers,timeout):
        if url.endswith('/api/inventory'): return R({'units':[{'sku':'G02f9f99c','expires_at':now-1,'grade':'B'}]})
        return R({'products':[{'sku':'G02f9f99c','name':'총각김치'}]})
    logic.httpx.get=expired
    assert run({'text':'김치 정보만','data':{'sku':'G02f9f99c'},'task_id':'i'},K())['stock']==0
    logic.httpx.get=old