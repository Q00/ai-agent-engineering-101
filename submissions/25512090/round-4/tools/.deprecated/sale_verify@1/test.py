def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict) and out.get('ok') is False
    out2 = run({'checkout_id': 'co-none', 'receipt': {}}, kit)
    assert isinstance(out2, dict) and out2.get('ok') is False
    return True
