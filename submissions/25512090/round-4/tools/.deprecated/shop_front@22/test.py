def test(run, kit):
    out = run({'text': '몽베스트 생수 재고 있나요? 가격도 알려 주세요.'}, kit)
    assert isinstance(out, dict) and 'reply' in out
    assert 'checkout_id' not in (out.get('data') or {})
    out2 = run({'text': 'x', 'data': {'checkout_id': 'co-none', 'receipt': {}}}, kit)
    assert isinstance(out2, dict) and out2.get('state') == 'rejected'
    return True
