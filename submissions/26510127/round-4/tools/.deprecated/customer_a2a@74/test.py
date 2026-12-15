def test(run, kit):
    import json
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'푹신 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'},{'sku':'S1','name':'푹신 소파','category':'가구/소파','grade':'B','list_price':1000,'unit_id':'u2','cert':'c2'},{'sku':'K2','name':'주방 키친타올','category':'생활/키친타올','grade':'A','list_price':800,'unit_id':'u3'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:R()
    try:
        a=run({'text':'소파 있어요?'},kit)
        assert '소파' in a['reply'] and '2개' in a['reply'] and '600 credits' in a['reply'] and '전액 환불' in a['reply']
        b=run({'text':'소파 결제할게요'},kit)
        p=json.loads(__import__('base64').urlsafe_b64decode(b['data']['checkout_jwt'].split('.')[1]+'=='))
        for k in ('id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'): assert k in p
        assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['private'] is True
        c=run({'text':'없는 냉장고'},kit)
        assert '현재 보유 카테고리' in c['reply']
    finally: __import__('httpx').get=old