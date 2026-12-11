def test(run=None, kit=None):
    from unittest.mock import Mock

    fn = run if callable(run) else logic.run
    test_inventory_snapshot_side_effect()
    buyer, task = "fixture-buyer", "fixture-task"
    confirmation = "구매확정 0123456789abcdef"
    args = dict(sku="Gab7c8b3d", grade="A", quantity=1, task_id=task,
                claimed_from=buyer, _waiting_from=buyer, _waiting_text="계란 A등급 가격?")
    book = {}

    def reserve(path, tmp, holds):
        book.update(holds)

    dk = DummyKit()
    dk._cap = "fixture-cap"
    with (patch.object(logic, "_fetch_inventory", return_value=MOCK_INV) as fetch,
          patch.object(logic, "_read_json", side_effect=lambda p, d: book if p == logic.RESERVE_FILE else d),
          patch.object(logic, "_reg_lookup", return_value=0),
          patch.object(logic, "_mavg_cost", return_value=0),
          patch.object(logic, "_write_json_atomic", side_effect=reserve) as write,
          patch.object(logic, "_audit_checkout"),
          patch.object(dk, "sign_jwt", Mock(return_value="eyJfixture.fixture.fake")) as sign):
        assert fn({"text": args["_waiting_text"]}, object()) == {"defer": True}
        quote = fn(dict(args, mode="quote"), dk)["quote"]
        fetch.assert_called_once_with(dk, snapshot=False)
        assert not write.called and not sign.called
        issue = dict(args, price=quote["price"], _waiting_text=confirmation)
        assert fn(issue, dk)["ok"] is False
        proof = logic._checkout_proof(dk._cap, task, buyer, confirmation, quote)
        assert fn(dict(issue, _checkout_auth=proof, price=quote["price"] + 1), dk)["ok"] is False
        assert not write.called and not sign.called
        issue["_checkout_auth"] = proof
        with patch.object(logic, "_compute_price", return_value=(quote["price"] + 1, "")):
            assert fn(issue, dk)["reconfirm"]
        assert not write.called and not sign.called
        with patch.object(logic, "_write_json_atomic", side_effect=OSError):
            assert fn(issue, dk)["ok"] is False
        assert not sign.called
        data = fn(issue, dk)["data"]
        assert data["price"] == quote["price"] and data["unit"] == "u-egg-a"
        assert book[data["unit"]]["price"] == quote["price"]
        assert fn(issue, dk)["ok"] is False and sign.call_count == 1
    return {"status": "ok"}
