def test(run, kit):
    r = run({'text': '재고 알려주세요'}, kit)
    assert isinstance(r, dict) and 'reply' in r and r.get('state') in ('input_required', 'completed')
    r2 = run({'text': 'zzqx 살게요'}, kit)
    assert isinstance(r2, dict) and 'reply' in r2 and r2.get('state') == 'input_required'
    r3 = run({'text': '결제', 'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'jaehoonang', 'tx_hash': '0x1'}}}, kit)
    assert r3.get('state') == 'rejected'
    return True
