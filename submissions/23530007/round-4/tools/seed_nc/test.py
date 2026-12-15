def test(run,kit):
    assert run({'who':'a','word':'b'},kit)['ok']
