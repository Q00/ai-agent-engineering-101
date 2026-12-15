def test(run, kit):
    r=run({},kit)
    assert r.get('ok') is True
    assert '커튼' not in r['text']
    assert '원가' not in r['text'] and '하한' not in r['text']
    assert 'kcwarni-mart에 물건 이름을 보내 주세요' in r['text']
