def test(run, kit):
    g = run.__globals__
    assert g['parse_json']('말 {"a": 1} 끝') == {'a': 1} and g['parse_json']('없음') is None
    assert g['parse_json']('```json\n{"intent": "buy", "pick": ["i1"]}\n```')['pick'] == ['i1']
    r = run({'text': '고등어 있어요?'}, kit)
    assert r['ok'] and len(r['managers']) >= 2
    owner = [m['name'] for m in r['managers'] if '고등어' in m['families']]
    assert not owner or r['order_for_text'][0] == owner[0]                                  # the family's owner is tried first
    assert '{who}' in g['SYSTEM'] and 'JSON' in g['SYSTEM']
