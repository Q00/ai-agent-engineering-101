def test(run, kit):
    r = run({"text": "생수 G00b8acf0 한 팩 주세요", "claimed_from": "test"}, kit)
    assert r["state"] == "completed" and isinstance(r.get("reply"), str) and r["reply"]
