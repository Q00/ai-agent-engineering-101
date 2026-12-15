def test(run, kit):
    r = run({"file": "README.md"}, kit)
    assert "playbook" in r["text"]
    assert run({"file": "skus.json", "key": "stock_first"}, kit)["fast"]
    return "ok"