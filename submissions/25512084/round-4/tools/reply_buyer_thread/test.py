def test(run, kit):
    result = run({'thread': 123, 'text': '재고 제안 테스트'}, kit)
    assert result.get('ok') is True
    assert result.get('thread') == 123
    assert result.get('tested') is True
    assert run({'thread': '123', 'text': 'x'}, kit).get('ok') is False
    assert run({'thread': 123, 'text': ''}, kit).get('ok') is False
