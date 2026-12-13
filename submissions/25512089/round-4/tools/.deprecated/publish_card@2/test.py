def test(run,kit):
    r=run({},kit)
    assert r['ok'] and 'A2A' in r['card']['description']
    assert 'ACP 세션은 지원하지 않습니다' in r['card']['description']
