def test(run, kit):
    result = run({}, kit)
    assert result.get('mode') == 'reply completion for the selected inventory and checkout'
