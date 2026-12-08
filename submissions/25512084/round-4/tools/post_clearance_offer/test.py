def test(run, kit):
    r=run({'text':'[테스트] 재고 할인 안내'},kit)
    assert r['ok'] is True
    assert r['posted'] is False
    assert r['text'].startswith('[테스트]')
    assert run({'text':''},kit)['ok'] is False
