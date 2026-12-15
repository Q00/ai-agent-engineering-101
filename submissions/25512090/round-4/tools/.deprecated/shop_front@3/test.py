def test(run, kit):
    out = run({'text': '재고 있어요?', 'claimed_from': 'tester'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out and isinstance(out['reply'], str)
    assert out.get('state') in ('input_required', 'completed', 'rejected')
    return True
