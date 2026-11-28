def test(run, kit):
    r = run({'text': '쌀 있나요?', 'who': '시험'}, kit)
    assert isinstance(r, dict)