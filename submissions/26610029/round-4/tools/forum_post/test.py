def test(run, kit):
    out = run({'text': '테스트'}, kit)
    assert out['status'] == 0
    assert out['body']['text'] == '테스트'
