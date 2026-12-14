def test(run, kit):
    out = run({'text': 'G00b8acf0 한 개 주세요', 'context_id': 't1'}, kit)
    assert isinstance(out, dict)
    assert isinstance(out.get('reply'), str) and out['reply']
    assert out.get('state') in ('completed', 'input_required', 'rejected')
    out2 = run({'text': '물건 있나요', 'data': {'acceptable': ['Gdeadbeef'], 'budget': 4000}, 'context_id': 't2'}, kit)
    assert isinstance(out2.get('reply'), str)
    return True
