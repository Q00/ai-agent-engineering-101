def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert "system_addition" in out
    assert "각 품목" in out["system_addition"]
    assert "결제서" in out["system_addition"]
