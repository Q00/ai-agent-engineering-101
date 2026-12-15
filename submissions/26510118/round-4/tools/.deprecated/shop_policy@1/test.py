from logic import LIMITS, allowed, edit, initial, view


def test(run, kit):
    doc = initial()
    assert doc['fixed']['minimum_cash'] == 1000000 and doc['fixed']['private_sales'] is True
    for key, (first, low, high) in LIMITS.items():
        assert doc['adjustable'][key] == first
        assert allowed(key, low) and allowed(key, high)
        assert not allowed(key, low - 1) and not allowed(key, high + 1)
        assert not allowed(key, True) and not allowed(key, str(first))
    assert allowed('display_skus', ['TV-1'])
    assert not allowed('display_skus', ['TV-1', 'TV-1'])
    for changes, reason in [({'minimum_cash': 0}, '근거'), ({'display_min_retail': 69999}, '근거'), ({'haggle_pct': 70}, ' '), ({'haggle_pct': 70, 'inquiry_min_retail': 1}, '근거')]:
        try:
            edit(doc, changes, reason, 'time')
        except ValueError:
            pass
        else:
            raise AssertionError('invalid changes accepted')
    assert doc['history'] == [] and doc['adjustable']['haggle_pct'] == 80
    updated = edit(doc, {'haggle_pct': 75}, '일지 근거', 'time')
    assert view(updated)['last_change'] == {'at': 'time', 'reason': '일지 근거', 'changes': {'haggle_pct': {'before': 80, 'after': 75}}}
    assert updated['fixed'] == doc['fixed'] and doc['adjustable']['haggle_pct'] == 80
    assert edit(updated, {'haggle_pct': 75}, '그대로', 'time') is updated
    assert run({'op': 'invalid'}, kit)['error'] == 'invalid_op'
