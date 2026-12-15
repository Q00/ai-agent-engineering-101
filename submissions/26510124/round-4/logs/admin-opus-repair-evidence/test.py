def test(run, kit):
    # Regression: count must equal len(args.items) with no +1 offset
    assert run({'items': []}, kit)['count'] == 0
    assert run({'items': ['a', 'b']}, kit)['count'] == 2
    # Missing items counts as empty
    assert run({}, kit)['count'] == 0
