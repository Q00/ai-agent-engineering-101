def test(run, kit):
    import json
    out=run({'text':'없는상품'},kit)
    assert 'state' in out and 'reply' in out
    assert kit.testing
