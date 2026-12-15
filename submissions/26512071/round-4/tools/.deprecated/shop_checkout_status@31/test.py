import json
class R:
    status_code=200
    def __init__(self,x): self.x=x
    def json(self): return self.x
class K:
    testing=False; market='http://x'
    def __init__(self): self.calls=[]
    def token(self,r): return 't'

def test(run,kit):
    assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},type('T',(),{'testing':True})())['testing']
    import logic
    old=logic.httpx.get
    def get(url,headers,timeout):
        if url.endswith('/api/inventory'): return R({'units':[{'sku':'G02f9f99c','expires_at':'2099-01-01T00:00:00+00:00','grade':'A','list_price':14500}]})
        return R({'products':[{'sku':'G02f9f99c','name':'총각김치'}]})
    logic.httpx.get=get
    k=K()
    out=run({'text':'G02f9f99c 가격정보만 구매아님','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'x'},k)
    assert out['state']=='completed' and out['stock']==1 and out['grade']=='A' and out['warranty_hours']==0
    assert '남은 시간' in out['reply'] and out['list_price']==14500
    logic.httpx.get=old
