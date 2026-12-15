def test(run,kit):
    import httpx,base64,json
    class R:
        def raise_for_status(self):pass
        def json(self):return {'inventory':[{'sku':'SKU1','name':'커튼 세트','category':'생활/커튼','list_price':1000,'units':[{'unit':'u1','grade':'A','cert':'c1'}]}]}
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        out=run({'text':'커튼 구매할게요'},kit); jwt=out.get('data',{}).get('checkout_jwt'); assert jwt
        p=jwt.split('.')[1]; p+='='*((4-len(p)%4)%4); obj=json.loads(base64.urlsafe_b64decode(p))
        assert set(obj)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
        assert obj['item']=='SKU1' and obj['price']==600 and obj['unit']=='u1' and obj['shop_url'] and obj['currency']=='credits' and obj['private'] is True
    finally:httpx.get=old