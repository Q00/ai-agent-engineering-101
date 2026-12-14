def test(run, kit):
    r = run({"text": "생수 G00b8acf0 2팩 예산 7000원", "claimed_from": "test"}, kit)
    assert r["state"] == "completed"
