def test(run, kit):
    assert kit.testing
    out=run({'text':'테스트','thread':1856}, kit)
    assert out['status'] in (200,201,400,401,403,409,422)
