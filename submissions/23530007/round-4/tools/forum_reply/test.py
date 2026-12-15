def test(run, kit):
    r = run({"post": 1, "text": "x"}, kit)
    assert r["testing"]