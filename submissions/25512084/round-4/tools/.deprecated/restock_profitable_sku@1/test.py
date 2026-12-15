def test(run, kit):
    import time
    class Resp:
        def __init__(self,status,data): self.status_code=status; self._data=data; self.text='mock'
        def json(self): return self._data
    class Client:
        def __init__(self,window_open=True,total=3000,expiry=None): self.window_open=window_open; self.total=total; self.expiry=expiry or time.time()+48*3600; self.posts=[]
        def get(self,url,**kw): return Resp(200,{'open':self.window_open,'opens_at':1,'closes_at':2})
        def post(self,url,**kw):
            self.posts.append((url,kw))
            if len(self.posts)==1:
                return Resp(402,{'quote':'q1','total':self.total,'pay':{'to':'0xabc','wei':'123','data':'0x'},'units':[{'unit':'u1','sku':'G0746760c','expires_at':self.expiry,'cost':self.total}]})
            return Resp(200,{'units':[{'unit':'u1'}]})
    import httpx
    oldget,oldpost=httpx.get,httpx.post
    for opened,total,expect in [(False,3000,False),(True,4200,False),(True,3000,True)]:
        c=Client(opened,total)
        httpx.get,httpx.post=c.get,c.post
        calls=[]
        kit.market='https://market.ourolabs.ai'
        kit.token=lambda role:'test-token'
        kit.pay=lambda to,wei,data,role='buyer': (calls.append((to,wei,data,role)) or ('0xtest', '0x'+'0'*64))
        out=run({'sku':'G0746760c','sale_price':4580},kit)
        assert out.get('ok') is expect, out
        assert len(calls)==(1 if expect else 0)
        if expect: assert c.posts[-1][1]['json']['quote']=='q1'
    httpx.get,httpx.post=oldget,oldpost
