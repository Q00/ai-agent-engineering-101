def test(run, kit):
    out = run({}, kit)
    assert out.get("error") == "text required"
    return True
