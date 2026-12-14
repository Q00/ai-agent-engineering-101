def test(run,kit):
    r=run({},kit)
    assert r['ok'] and r['card']['skills'][0]['id']=='water-checkout'
    assert '2,850' in r['card']['description'] and 'ACP 세션은 지원하지 않습니다' in r['card']['description']
