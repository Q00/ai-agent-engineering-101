import base64,json

def dec(s):
    return json.loads(base64.urlsafe_b64decode(s+'='*((4-len(s)%4)%4)))

def test(run,kit):
    out=run({'text':'소파 구매할게요'},kit)
    assert out.get('state')=='completed'
    jwt=out.get('data',{}).get('checkout_jwt','')
    assert jwt.count('.')==2
    p=dec(jwt.split('.')[1])
    for k in ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']: assert k in p
    assert p['currency']=='credits' and p['private'] is True and p['price']>=300
    out=run({'text':'없는상품'},kit)
    assert out['state']=='completed'