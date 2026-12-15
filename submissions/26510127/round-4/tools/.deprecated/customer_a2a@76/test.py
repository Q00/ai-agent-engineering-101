def test(run,kit):
    import base64,json
    r=run({'text':'소파 결제할게','task_id':'t1'},kit)
    jwt=r.get('data',{}).get('checkout_jwt'); assert jwt
    p64=jwt.split('.')[1]; p64 += '='*((4-len(p64)%4)%4)
    p=json.loads(base64.urlsafe_b64decode(p64).decode())
    for k in ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']: assert k in p
    assert p['item'] and p['private'] is True and p['currency']=='credits'
    assert isinstance(p['price'],int) and p['price']>=300 and p['shop_url']