def test(run,kit):
    r=run({},kit)
    assert r['ok'] and len(r['card']['skills'])==3
    assert 'Gab7c8b3d' in r['card']['description'] and '8,400' in r['card']['description']
    assert 'ACP 세션은 지원하지 않습니다' in r['card']['description']
