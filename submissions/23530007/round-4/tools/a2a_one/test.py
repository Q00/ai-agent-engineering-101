def test(run, kit):
    assert run({'_norm_test': 'x'}, kit)['text'] == 'x'
