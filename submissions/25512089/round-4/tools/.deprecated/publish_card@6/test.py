def test(run,kit):
    r=run({},kit)
    assert r['ok'] and len(r['card']['skills'])==4
    assert 'G0746760c' in r['card']['description'] and '3,206' in r['card']['description']
    assert 'ACP 세션은 지원하지 않습니다' in r['card']['description']
