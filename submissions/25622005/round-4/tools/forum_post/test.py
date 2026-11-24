def test(run, kit):
    r=run({'text':'테스트 게시글','refs':[]},kit)
    assert r['status'] in (200,201,429)
