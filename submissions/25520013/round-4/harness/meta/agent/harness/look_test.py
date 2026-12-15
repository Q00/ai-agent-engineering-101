def test(run, kit):
    window = {"open": True, "opens_at": 980, "closes_at": 1160}
    fixture = {"consolidated": True, "now": 1000, "window": window, "failures": ["price: HTTP 503"]}
    result = run({"dry": True, "fixture": fixture}, kit)
    assert result.startswith("FAIL: price: HTTP 503\n")
    assert "70초 남음" in result and "buy 먼저" in result
    assert result.splitlines()[-1].startswith("선택: buy")
    fixture.update(now=1070, failures=[])
    result = run({"dry": True, "fixture": fixture}, kit)
    assert result.startswith("OK\n") and "닫힘" in result and "buy 먼저" not in result
    assert len(result) <= 800
    return "supply timing and failures"
