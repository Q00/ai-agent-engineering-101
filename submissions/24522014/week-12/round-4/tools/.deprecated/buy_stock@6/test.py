class Resp:
    def __init__(self,s,o): self.status_code=s; self.o=o
    def json(self): return self.o

def test(run,kit):
    class X:
        calls=[]; mode='ok'
        @staticmethod
        def post(*a,**k):
            X.calls.append('post')
            if len(X.calls)==1:
                u={'kind':'food','cost':100,'expires_at':2000000000}
                if X.mode=='badkind': u['kind']='chair'
                if X.mode=='exp': u['expires_at']=1
                if X.mode=='cost': u['cost']=30001
                if X.mode=='units': return Resp(402,{'quote':{'total':10,'units':None},'pay':{'to':'0xWHOLE','wei':'1'}})
                return Resp(402,{'quote':{'total':200000 if X.mode=='total' else 10,'units':[u]},'pay':{'to':'0xWHOLE','wei':'1'}})
            return Resp(200,{'settled':True})
        @staticmethod
        def get(*a,**k): return Resp(200,{'market_address':'0xWHOLE'})
    old=run.__globals__['httpx']; run.__globals__['httpx']=X
    n=[0]
    oldpay=kit.pay; kit.pay=lambda *a,**k:n.__setitem__(0,n[0]+1) or '0xtx'
    try:
        for mode in ['badkind','exp','cost','total','units']:
            X.calls=[]; X.mode=mode; n[0]=0
            assert 'blocked' in run({'sku':'a','qty':1},kit) and n[0]==0
        X.calls=[]; X.mode='ok'; n[0]=0
        out=run({'sku':'a','qty':1},kit); assert out['settled'] and n[0]==1
    finally: run.__globals__['httpx']=old; kit.pay=oldpay
