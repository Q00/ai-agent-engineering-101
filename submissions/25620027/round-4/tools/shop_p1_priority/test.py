def test(run, kit):
    result=run({'op':'p1_priority_fixture','text':'실큰두부 B등급 있습니까?'},kit)
    assert result['clean'] and result['kept_other'] and result['issued'] == 'b-open'
    assert result['busy'] == ['G5c96ee78'] and not result['preview']
