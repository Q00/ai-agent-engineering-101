def test(run, kit):
    assert kit.testing
    out=run({},kit)
    assert out=={'state':'rejected','reason':'testing'}
