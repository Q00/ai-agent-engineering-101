import time

def test(run,kit):
    class R:
        def __init__(self,o): self.o=o
        def raise_for_status(self): pass
        def json(self): return self.o
    rows=[{'seq':i+1,'kind':'noise','data':{}} for i in range(500)]
    rows += [{'seq':501,'kind':'settle','timestamp':time.time(),'data':{'sku':'food','name':'맛있는 식품','amount':1200}}, {'seq':502,'kind':'supply','timestamp':time.time(),'data':{'sku':'food','total':600,'qty':1}}]
    class X:
        n=0
        @staticmethod
        def get(*a,**k):
            X.n+=1; return R(rows[:500] if X.n==1 else rows[500:])
    old=run.__globals__['httpx']; run.__globals__['httpx']=X
    try:
        o=run({},kit); assert o['sales'][0]['sales_count']==1; assert o['sales'][0]['sale_price_median']==1200; assert o['sales'][0]['cost_median']==600; assert X.n==2
    finally: run.__globals__['httpx']=old
    class E:
        @staticmethod
        def get(*a,**k): return R([])
    run.__globals__['httpx']=E
    try:
        o=run({'after':5},kit); assert o['sales']==[]
    finally: run.__globals__['httpx']=old
