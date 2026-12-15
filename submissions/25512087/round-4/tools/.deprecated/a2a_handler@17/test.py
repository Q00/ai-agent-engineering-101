def test(run, kit):
    a=run({'text':'세탁세제 필요해요','claimed_from':'test'},kit)
    assert '세탁세제' in a.get('reply','') and 'checkout_jwt' not in a.get('data',{})
    b=run({'text':'일반 샴푸 주세요','claimed_from':'test'},kit)
    assert '샴푸' in b.get('reply','') and 'checkout_jwt' not in b.get('data',{})
    c=run({'text':'생수 주세요','claimed_from':'test'},kit)
    assert '생수' in c.get('reply','')
    if 'checkout_jwt' in c.get('data',{}): assert c['data'].get('sku')
