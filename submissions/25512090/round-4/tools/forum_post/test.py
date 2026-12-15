def test(run, kit):
    r = run({'text': '테스트 게시글', 'thread': 'shop'}, kit)
    assert r.get('ok') is True and r.get('dry_run') is True
    r2 = run({'text': ''}, kit)
    assert 'error' in r2
    return True
