def test(run, kit):
    r=run({'mode':'selftest'},kit)
    assert r.get('ok') is True, r
    hits=r.get('hits') or []
    assert '더 넉넉한 재고 있나요' in hits, hits
    assert '단순 구매 문의' not in hits, hits
    r2=run({'mode':'dry_run'},kit)
    assert r2.get('ok') is True, r2
    return True
