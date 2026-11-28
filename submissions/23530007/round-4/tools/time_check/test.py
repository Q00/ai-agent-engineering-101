def test(run, kit):
    r = run({'text': '쌀 있나요?'}, kit)
    assert 'total_s' in r and isinstance(r['calls'], list)
