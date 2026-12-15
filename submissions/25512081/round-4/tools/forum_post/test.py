def test(run, kit):
    r = run({'text': '테스트 공지'}, kit)
    assert r['ok'] and r['dry_run'] and r['body']['text'] == '테스트 공지'
    r2 = run({'text': ''}, kit)
    assert not r2['ok']
