def test(run, kit):
    _test_restock_disabled(run)
    assert kit.testing
    assert callable(run)
    result = run({}, kit)
    assert isinstance(result, dict)
    assert 'ok' in result


def _test_restock_disabled(run):
    import json, os, tempfile
    from pathlib import Path
    from contextlib import ExitStack
    from unittest.mock import patch

    class NoKit:
        def __getattr__(self, name):
            raise AssertionError("no identity, network, quote, or payment when restock is off: " + name)

    cwd = os.getcwd()
    with ExitStack() as stack:
        case = stack.enter_context(tempfile.TemporaryDirectory(prefix="restock-paused-fixture-"))
        os.chdir(case)
        stack.callback(os.chdir, cwd)
        Path("policy.json").write_text(json.dumps({"allow_restock": False}), encoding="utf-8")
        stack.enter_context(patch.object(run.__globals__["httpx"], "Client", side_effect=AssertionError("no HTTP client")))
        args = {"sku": "G11111111", "qty": 1}
        assert run(args, NoKit()) == {"ok": False, "blocked": "allow_restock=false", "message": '사장님이 사입을 꺼 두었습니다. 다시 켜질 때까지 supply_stock·restock 관련 조회를 하지 말고 손님 응대와 판매에 집중하세요.'}
        assert run({}, NoKit())["blocked"] == "allow_restock=false"
