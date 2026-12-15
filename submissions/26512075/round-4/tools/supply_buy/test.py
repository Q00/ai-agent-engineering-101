def test(run, kit):
    import copy
    import hashlib
    from unittest.mock import Mock, mock_open, patch
    import httpx

    sku = "fixture-detergent"
    address = "0x" + "a" * 40
    qid = "q-test"
    data = "0x" + hashlib.sha256(qid.encode()).hexdigest()
    unit = {"unit": "u-1", "sku": sku, "kind": "goods", "cost": 900, "expires_at": None}
    quote = {"quote": qid, "expires_in": 120, "goods": 1800, "storage": 10, "forum_fees": 5,
             "units": [unit, dict(unit, unit="u-2")], "total": 1815,
             "pay": {"to": address, "wei": "18150", "data": data}}
    args = {"mode": "buy", "sku": sku, "qty": 2}
    state = {}
    requests = []
    wallet = Mock(market="https://market.example")
    wallet.token.return_value = "fixture"
    wallet.pay.return_value = "tx-test"
    def send(request):
        import json
        if request.url.path == "/api/chain":
            return httpx.Response(200, json={"market_address": address, "credit_wei": 10})
        if request.url.path == "/api/inventory":
            return httpx.Response(200, json={"units": []})
        body = json.loads(request.content)
        requests.append(body)
        return httpx.Response(200, json={"ok": True}) if "tx_hash" in body else httpx.Response(402, json=candidate)

    factory = httpx.Client
    with (patch.dict(run.__globals__, {"open": mock_open(), "load": lambda: copy.deepcopy(state),
                                      "save": lambda value: state.update(copy.deepcopy(value))}),
          patch("fcntl.flock") as lock,
          patch("httpx.Client", side_effect=lambda **kwargs: factory(transport=httpx.MockTransport(send), **kwargs))):
        for change in ({"sku": None}, {"sku": ""}, {"sku": " "}, {"qty": True}, {"qty": 0}, {"qty": 4}, {"mode": "other"}):
            bad = dict(args, **change)
            try:
                run(bad, wallet)
            except ValueError:
                continue
            raise AssertionError("invalid input accepted")
        assert not requests
        for change in (
            {"units": [unit, dict(unit, unit="u-2", sku="rice")]},
            {"units": [unit]}, {"units": [unit, unit]}, {"sku": "rice"}, {"qty": 1},
            {"units": [unit, dict(unit, unit="u-2", kind="food")]},
            {"units": [unit, dict(unit, unit="u-2", expires_at=1)]}, {"expires_in": 0},
            {"goods": 1799}, {"total": 1816}, {"storage": 50000, "total": 51805},
            {"pay": dict(quote["pay"], to="0x" + "b"*40)}, {"pay": dict(quote["pay"], wei="10")},
            {"pay": dict(quote["pay"], data="0x00")},
        ):
            candidate = dict(quote, **change)
            assert run(args, wallet)["error"] == "unsafe quote"
            wallet.pay.assert_not_called()
            assert not state
        lock.side_effect = BlockingIOError
        assert "error" in run(args, wallet)
        lock.side_effect = None
        candidate = copy.deepcopy(quote)
        requests.clear()
        result = run(args, wallet)
        assert result["status"] == 200 and state["sku"] == sku and state["qty"] == 2
        assert requests == [{"sku": sku, "qty": 2}, {"quote": qid, "tx_hash": "tx-test"}]
        wallet.pay.assert_called_once_with(address, 18150, data, role="shop")
        assert run(args, wallet)["status"] == 200
        assert wallet.pay.call_count == 1

        # Replay a v1 payment awaiting settlement with no selected SKU stored.
        state.pop("sku")
        state.pop("qty")
        state["status"] = "payment_submitted"
        assert run(args, wallet)["error"].startswith("previous payment pending")
        requests.clear()
        assert run({"mode": "recover"}, wallet)["status"] == 200
        assert requests == [{"quote": qid, "tx_hash": "tx-test"}]
        assert wallet.pay.call_count == 1

        state.clear()
        candidate["units"] = [dict(u, sku="rice", kind="food", expires_at=4102444800) for u in quote["units"]]
        assert run(dict(args, sku="rice"), wallet)["status"] == 200
        assert wallet.pay.call_count == 2
    import sqlite3
    from contextlib import closing
    from unittest.mock import patch
    from uuid import uuid4

    sku = "G2d703bf8"
    candidate = dict(quote, units=[dict(u, sku=sku) for u in quote["units"]])
    clock = [1000]
    inventory = []
    closed = True
    settlements = []
    def supply(request):
        import json
        if request.url.path == "/api/inventory":
            return httpx.Response(200, json={"units": inventory})
        if request.url.path == "/api/chain":
            return httpx.Response(200, json={"market_address": address, "credit_wei": 10})
        body = json.loads(request.content)
        if "tx_hash" in body:
            settlements.append(body)
            if len(settlements) == 1:
                raise httpx.ReadTimeout("settlement response lost")
            return httpx.Response(200, json={"ok": True})
        assert body == {"sku": sku, "qty": 2}
        if closed:
            return httpx.Response(429, json={"opens_at": 1100})
        return httpx.Response(402, json=candidate)

    db = "file:" + uuid4().hex + "?mode=memory&cache=shared"
    wallet.reset_mock()
    wallet.address.return_value = address
    def process():
        return run({"mode": "process"}, wallet)
    def reserve(key, cap):
        return run({"mode": "reserve", "request_id": key, "sku": sku, "qty": 2, "max_total": cap}, wallet)
    with (closing(sqlite3.connect(db, uri=True)), patch.dict(run.__globals__, {"open": mock_open(), "load": lambda: None, "ORDERS": db}),
          patch("fcntl.flock"), patch("time.time", side_effect=lambda: clock[0]),
          patch("httpx.Client", side_effect=lambda **kw: factory(transport=httpx.MockTransport(supply), **kw))):
        first, second, duplicate = "1"*32, "2"*32, "3"*32
        assert reserve(first, 1814)["reserved"] == first
        assert reserve(duplicate, 1814)["reserved"] == first
        assert "error" in reserve(first, 1815)
        process()
        assert process()["wait"] == 60
        closed = False
        clock[0] = 1100
        process()
        assert "상한" in process()["notice"]["message"]
        wallet.pay.assert_not_called()
        run({"mode": "ack", "id": first}, wallet)
        assert reserve(second, 1815)["reserved"] == second
        process()
        wallet.pay.assert_called_once_with(address, 18150, data, role="shop")
        clock[0] += 31
        process()
        assert settlements == [{"quote": qid, "tx_hash": "tx-test"}] * 2
        clock[0] += 2
        inventory[:] = [dict(u, sku="wrong") for u in candidate["units"]]
        process()
        assert "notice" not in process()
        inventory[:] = candidate["units"]
        clock[0] += 31
        process()
        assert "입고 확인" in process()["notice"]["message"]
        assert process()["notice"]["id"] == second
        run({"mode": "ack", "id": second}, wallet)
        assert "입고 확인" in reserve(second, 1815)["reply"]
        assert reserve(duplicate, 1814)["reserved"] == first
        assert "notice" not in process() and wallet.pay.call_count == 1

        # The signer may have broadcast before a timeout. Never retry the transfer.
        inventory.clear()
        candidate = dict(candidate, quote="q-unknown", pay=dict(candidate["pay"],
                         data="0x" + hashlib.sha256(b"q-unknown").hexdigest()))
        wallet.pay.side_effect = TimeoutError("receipt unavailable")
        assert reserve("4"*32, 2000)["reserved"] == "4"*32
        process()
        clock[0] += 31
        process()
        assert "재송금" in reserve("4"*32, 2000)["reply"]
        assert wallet.pay.call_count == 2
    return "verified quote checks, v1 recovery, reservation retries, budget, settlement replay and exact inventory"
