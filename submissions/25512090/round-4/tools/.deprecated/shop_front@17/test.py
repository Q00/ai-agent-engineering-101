def test(run, kit):
    out = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {}}}, kit)
    assert isinstance(out, dict) and out.get('state') == 'rejected'
    out2 = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'jaehoonang', 'amount': 1, 'tx_hash': '0x0'}}}, kit)
    assert isinstance(out2, dict) and out2.get('state') == 'rejected'
    out3 = run({'text': '안녕하세요'}, kit)
    assert isinstance(out3, dict) and isinstance(out3.get('reply'), str)
    assert out3.get('state') in ('input_required', 'completed', 'rejected')
    return True
