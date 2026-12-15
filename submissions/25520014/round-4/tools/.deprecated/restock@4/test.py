def test(run, kit):
    class Resp:
        status_code=200
        def json(self): return {'opens_at':0,'closes_at':9999999999}
        @property
        def is_success(self): return True
    class H:
        def __init__(self): self.pays=0; self.posts=[]
        def get(self,u,**k):
            if 'catalog' in u:
                return type('R',(),{'json':lambda s:{'items':[{'sku':'S','name':'새청무 쌀 5kg'}]}})()
            return Resp()
        def post(self,u,**k):
            if 'supply' in u and k.get('json',{}).get('sku'):
                return type('R',(),{'status_code':402,'json':lambda s:{'pay':{'to':'0x1','wei':1,'data':'0x'}}})()
            return Resp()
    import sys
    old=sys.modules.get('httpx'); sys.modules['httpx']=H()
    class K:
        market='https://market.ourolabs.ai'; testing=True
        def pay(self,*a,**k): return '0xtx'
    try:
        r=run({'sku':'S','qty':3},K()); assert r['ok'] or r['reason'] in ('pending payment exists',)
    finally:
        if old: sys.modules['httpx']=old
