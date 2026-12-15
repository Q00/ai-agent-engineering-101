def test(run, kit):
    out = run({'text': '재고 있어요?'}, kit)
    assert isinstance(out.get('reply'), str)
    assert out.get('state') in ('input_required', 'completed', 'rejected')
    out2 = run({'text': '안녕하세요'}, kit)
    assert isinstance(out2.get('reply'), str)
    out3 = run({'text': '결제했어요', 'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'x', 'tx_hash': ''}}}, kit)
    assert out3.get('state') == 'input_required'
    assert isinstance(out3.get('reply'), str) and out3.get('reply')
    return True
