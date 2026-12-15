import httpx

def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'소파베드','category':'가구/소파','list_price':1000,'grade':'A','unit_id':'u1','cert':'c1'}]}
    old=httpx.get; httpx.get=lambda *a,**k: Resp()
    try:
        o=run({'text':'소파 있나요?'},kit); assert '소파베드' in o['reply'] and '600' in o['reply']
        o=run({'text':'소파 구매할게요'},kit); assert o.get('data',{}).get('checkout_jwt') and o.get('state')=='completed'
    finally: httpx.get=old
