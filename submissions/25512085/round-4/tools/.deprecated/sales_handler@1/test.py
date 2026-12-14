def test(run, kit):
    result = run({'text': '콩나물 추천해 주세요'}, kit)
    assert result.get('defer') is True
