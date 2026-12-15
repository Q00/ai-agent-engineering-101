def test(run,kit):
    r=run({'text':'소파'},kit)
    assert '마감세일' in r['reply'] or '카테고리' in r['reply']