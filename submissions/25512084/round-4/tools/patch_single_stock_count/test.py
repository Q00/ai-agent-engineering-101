def test(run,kit):
    g=run.__globals__;g['verify']()
    src='def _dispatch(): return _single_sku_count()\ndef _single_sku_count(): pass\ndef _parse_count_units(): pass\ndef _count_snapshot(): pass\ndef _sku_count_request(): pass\n'
    out=g['candidate'](src)
    assert out.count(g['TAG'])==1 and g['candidate'](out)==out
    try:g['candidate']('pass')
    except KeyError:pass
    else:raise AssertionError('missing dispatch accepted')
