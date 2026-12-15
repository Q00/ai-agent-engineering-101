def test(run, kit):
    out = run({'text': '', 'data': {}}, kit)
    assert isinstance(out, dict) and isinstance(out.get('reply'), str)
    assert out.get('state') in ('completed', 'input_required', 'rejected')
    out2 = run({'text': '없는물건 주세요', 'data': {}}, kit)
    assert isinstance(out2.get('reply'), str)
    assert 'checkout_jwt' not in (out2.get('data') or {})
    out3 = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {}}}, kit)
    assert out3.get('state') == 'rejected'
    return True
