import math
def test(run,kit):
    class R:
        def json(self): return {'units':[{'sku':'A','name':'사과','cost':100,'grade':'A','unit':'u1'}]}
    old=run.__globals__['httpx']; run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())})
    kit.sign_jwt=lambda p,r:'jwt'; kit.sign=lambda p,r:'sig'; kit.token=lambda r:'t'
    try:
        x=run({'text':'사과 구매할게'},kit); assert x['state']=='completed' and x['data']['checkout_jwt']=='jwt' and x['data']['receipt_sig']=='sig' and x['data']['receipt']['price']>=math.ceil((110+210)/.99)
    finally: run.__globals__['httpx']=old
