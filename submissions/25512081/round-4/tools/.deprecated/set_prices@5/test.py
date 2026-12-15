def test(run, kit):
    r = run({'median': {}}, kit)
    assert isinstance(r, dict) and r.get('ok') is True
    assert 'override' in r['prices'] and 'median' in r['prices']
    return True
