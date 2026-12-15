def test(run, kit):
    out = run({'text': '몽베스트 생수 가격 알려 주세요'}, kit)
    assert isinstance(out, dict) and 'reply' in out and 'state' in out
    bad = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {'tx_hash': '0x0'}}}, kit)
    assert isinstance(bad, dict)
    assert '판매가 확정' not in bad.get('reply', '')
    return True
