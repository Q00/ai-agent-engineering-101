def test(run, kit):
    r = run({'text': '안녕하세요'}, kit)
    assert isinstance(r.get('reply'), str)
    assert r.get('state') in ('input_required', 'completed', 'rejected')
    r2 = run({'text': '', 'data': {'checkout_id': 'co-nonexistent', 'receipt': {'shop': 'jaehoonang', 'tx_hash': '0x0'}}}, kit)
    assert r2.get('state') == 'rejected'
    r3 = run({'text': '존재하지않는물건xyz 주세요'}, kit)
    assert isinstance(r3.get('reply'), str)
    return True
