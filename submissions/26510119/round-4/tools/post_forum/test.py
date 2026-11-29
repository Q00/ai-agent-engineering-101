def test(run, kit):
    r = run({'text': '테스트 게시글입니다.'}, kit)
    assert r['ok'] is True
    e = run({'text': ''}, kit)
    assert e['ok'] is False
