def test(run, kit):
    class Resp:
        status_code = 402
        content = b'1'
        def json(self):
            return {'quote':'q1','total':10,'pay':{'to':'0xto','wei':'10000000000000000','data':'0x00'},'units':[]}
    class H:
        def __init__(self): self.calls=[]
        def post(self, url, json=None, headers=None, timeout=None):
            self.calls.append(json)
            if len(self.calls)==1: return Resp()
            x=Resp(); x.status_code=200; x.json=lambda:{'ok':True}; return x
    import logic
    old=logic.httpx.post
    oldpay=kit.pay
    try:
        h=H(); logic.httpx.post=h.post; kit.pay=lambda to,wei,data,role='buyer':'0x'+'0'*64
        out=run({'sku':'GTEST','qty':1},kit)
        assert out['ok'] is True
        assert h.calls[1]=={'quote':'q1','tx_hash':'0x'+'0'*64}
    finally:
        logic.httpx.post=old; kit.pay=oldpay