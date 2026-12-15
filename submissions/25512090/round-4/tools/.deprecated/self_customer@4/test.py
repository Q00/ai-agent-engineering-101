def test(run, kit):
    r = run({'text': '재고 알려주세요'}, kit)
    assert isinstance(r, dict)
    return True
