def test(run, kit):
    r = run({'text': '안녕하세요', 'data': {}}, kit)
    return isinstance(r, dict) and 'reply' in r and 'state' in r
