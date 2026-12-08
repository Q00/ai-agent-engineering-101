def test(run,kit):
    r=run({},kit)
    assert r['ok']
    assert r['card']['description'].startswith('kingsssik 살림가게. 지금 파는 것:')
    assert '삼성 냉장고' in r['card']['description']
    assert len(r['card']['skills'])==5
