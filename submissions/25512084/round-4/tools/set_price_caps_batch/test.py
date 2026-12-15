import json,os,ast,httpx
def test(run,kit):
    os.makedirs('data',exist_ok=True)
    open('data/merchant_v59.py','w').write("CAP={'g35745411':5900}\nGRADE_CAP={\n ('g02f9f99c','c'):5200,\n}\nNAMES=()\n")
    inv={'body':{'items':[{'sku':'G02f9f99c','grade':'C','list_price':14500,'expires_at':9999999999}]}}
    class R:
        def __init__(self,d):self.d=d
        def json(self):return self.d
    old=httpx.get
    httpx.get=lambda *a,**k:R(inv)
    try:
        x=run({'caps':[{'sku':'G02f9f99c','grade':'C','price':4900}]},kit)
        assert x['applied'] and x['applied'][0]['price']==4900, x
        src=open('data/merchant_v59.py').read()
        assert '4900' in src
        d=ast.literal_eval(src[src.index('GRADE_CAP=')+len('GRADE_CAP='):src.index('\nNAMES')])
        assert d[('g02f9f99c','c')]==4900
    finally:
        httpx.get=old
