def test(run, kit):
    out = run({'talk_lines': 3}, kit)
    assert 'owner_policy' in out and 'agent_policy' in out
    assert 'talk_tail' in out
