def test(run, kit):
    out = run({'text': '재고 있어요?', 'claimed_from': 'tester'}, kit)
    assert isinstance(out, dict)
    assert isinstance(out.get('reply'), str)
    assert out.get('state') in ('input_required', 'completed', 'rejected')
    return True
