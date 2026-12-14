def test(run,kit):
    r=run({},kit)
    assert r['ok'] and len(r['card']['skills'])==2
    assert 'G08f8a849' in r['card']['description'] and '10,620' in r['card']['description']
    assert 'ACP 세션은 지원하지 않습니다' in r['card']['description']
