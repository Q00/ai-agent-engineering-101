def test(run, kit):
    out=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
    assert kit.testing
    out=run({'text':'결제','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    if 'checkout_jwt' in out.get('data',{}):
        import base64,json
        p=out['data']['checkout_jwt'].split('.')[1]
        p += '='*((4-len(p)%4)%4)
        obj=json.loads(base64.urlsafe_b64decode(p))
        for k in ['item','price','unit','shop_url']:
            assert k in obj and obj[k] not in [None,'']
