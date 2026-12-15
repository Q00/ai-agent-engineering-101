def test(run, kit):
    assert kit.testing
    out = run({"sku":"G00327e80","qty":0}, kit)
    assert out["ok"] is False