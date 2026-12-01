def test(run, kit):
    import uuid
    tag = uuid.uuid4().hex[:8]
    sp = 'test_state.json'
    lp = 'test_ledger.jsonl'
    inv = [
        {'unit': 'U1' + tag, 'sku': 'G1', 'name': '쌀 5kg', 'category': '식품>곡물>쌀', 'list_price': 20000, 'grade': 'A', 'expires_at': '2027-01-01'},
        {'unit': 'U2' + tag, 'sku': 'G2', 'name': '김 전장', 'category': '식품>해조류>김', 'list_price': 8000, 'grade': 'A', 'expires_at': '2027-01-01'},
        {'unit': 'U3' + tag, 'sku': 'G3', 'name': '보리차', 'category': '식품>차>보리차', 'list_price': 5000, 'grade': 'A', 'expires_at': '2027-01-01'},
    ]
    def call(text, ctx):
        return run({'text': text, 'context_id': ctx + tag, 'claimed_from': 'tester', '_inventory': inv, '_state': sp, '_ledger': lp}, kit)
    r1 = call('쌀 있어요?', 'c1')
    assert r1.get('defer') is not True, 'rice should be offered'
    assert not (r1.get('data') or {}).get('checkout_jwt'), 'first inquiry must not checkout'
    assert '20,000' in r1['reply'], r1
    r2 = call('결제는 보류할게요', 'c1')
    assert not (r2.get('data') or {}).get('checkout_jwt'), 'hold must not checkout'
    r3 = call('살게요', 'c1')
    assert (r3.get('data') or {}).get('checkout_jwt'), 'accept must checkout'
    r4 = call('김 주세요', 'c2')
    assert not (r4.get('data') or {}).get('checkout_jwt'), 'new session must not checkout'
    assert '8,000' in r4['reply'], r4
    r5 = call('국내산 시금치', 'c3')
    assert r5.get('defer') is True, 'unknown item must defer'
    return True
