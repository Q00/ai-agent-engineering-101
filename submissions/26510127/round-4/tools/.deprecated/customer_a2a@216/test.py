import base64,json

def test(run,kit):
    out=run({'text':'소파 구매하고 결제할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert out.get('state')=='completed' and 'checkout_jwt' in out.get('data',{})
    parts=out['data']['checkout_jwt'].split('.'); assert len(parts)==3
    pad='='*((4-len(parts[1])%4)%4); p=json.loads(base64.urlsafe_b64decode((parts[1]+pad).encode()))
    for k in ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']: assert k in p
    assert p['currency']=='credits' and p['private'] is True and isinstance(p['price'],int) and p['price']>=300
    out2=run({'text':'없는상품을 보여줘','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert '현재 보유 카테고리:' in out2['reply']