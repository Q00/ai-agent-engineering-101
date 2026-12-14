def test(run, kit):
    g = run.__globals__
    assert g['parse_json']('말 {"a": 1} 끝') == {'a': 1} and g['parse_json']('없음') is None
    assert g['parse_json']('```json\n{"intent": "buy", "pick": ["i1"]}\n```')['pick'] == ['i1']
    order = run({'text': '고등어 있어요?'}, kit)['order_for_text']
    owner = [n for p, n, f in g['managers']() if '고등어' in f]
    assert len(order) >= 2 and (not owner or order[0] == owner[0])                # the family's owner is tried first
