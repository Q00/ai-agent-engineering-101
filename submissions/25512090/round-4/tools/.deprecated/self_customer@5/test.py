def test(run, kit):
    out = run({'text': 'ping'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out or 'error' in out
    return True
