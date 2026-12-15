def test(run, kit):
    out = run({'text': 'ping'}, kit)
    assert out['dry_run'] is True
    assert out['text'] == 'ping'
