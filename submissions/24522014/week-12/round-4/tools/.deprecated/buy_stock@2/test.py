class Resp:
    def __init__(self,s,o): self.status_code=s; self.o=o
    def json(self): return self.o

def test(run,kit):
    seq=[Resp(402,{'quote':'q','pay':{'to':'0xWHOLE','wei':'7'}}),Resp(503,{}),Resp(200,{'settled':True})]
    class X:
        i=0
        @staticmethod
        def post(*a,**k):
            z=X.i; X.i+=1; return seq[z]
        @staticmethod
        def get(*a,**k): return Resp(200,{'wallet':'0xWHOLE'})
    old_http=run.__globals__['httpx']; run.__globals__['httpx']=X
    oldpay=kit.pay; kit.pay=lambda *a,**k:'0xtx'
    try:
        out=run({'sku':'a','qty':1},kit)
        assert out.get('settled') is True and X.i==3
    finally:
        run.__globals__['httpx']=old_http; kit.pay=oldpay
