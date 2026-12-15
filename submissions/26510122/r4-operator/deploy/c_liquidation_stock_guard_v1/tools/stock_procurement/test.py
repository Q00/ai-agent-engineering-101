"""Run the original stock suite and verify acquisition policy at the actual payment boundary."""
from hashlib import sha256
from pathlib import Path

BASE_TEST = Path("host_inputs/stock-procurement-11-test-frozen.py")
TEST_SHA = "f729492ad29200af6f829f107aea6651d0ac7605ebbf47b89c6a036aba905780"
SCENARIOS = "        with patch.object(src['time'], 'time', return_value=now):"
SUPPLY_QTY = "            assert request['qty'] == 1"
EXERCISE = """
        with patch.object(src['time'], 'time', return_value=now):
            for liquidity in (True, False):
                for grades, profile_version, want_pay, reason in (
                    (("A",), 2, True, None), (("B",), 2, True, None),
                    (("C",), 2, False, "clearance_grade_excluded_no_payment"),
                    (("A", "C"), 2, False, "invalid_or_unavailable_quote_no_payment" if liquidity
                     else "clearance_grade_excluded_no_payment"),
                    (("C",), 1, True, None),
                    (("C",), 0, True, None),
                ):
                    with scenario() as (stock, db, market, _):
                        profile_path = Path("codex-r4/c-clearance-profile.json")
                        profile_path.parent.mkdir()
                        if profile_version:
                            fields = dict(schema=f"r4-c-clearance-profile.v{profile_version}", enabled=True)
                            if profile_version == 2:
                                fields["cost_recovery_bps"] = 5000
                            profile_path.write_text(json.dumps(fields))
                            profile_path.chmod(0o600)

                        market.inv.update(storage_due_with_next_lot=0, next_dislike_fee=0)
                        if liquidity:
                            ident = prepare(stock, db, market)
                        else:
                            stock.admitted = False
                            draft = stock.context(db, market, now, 10)
                            ident = draft["plan"]
                            assert stock.plan(db, market, now, ident, request()) == {"status": "ready", "lines": 1}
                            if len(grades) == 2:
                                # Represent a legacy ready restock lot, which permits a multi-unit line.
                                plan = sales.one(db, "SELECT decision FROM stock_plan WHERE id=?", ident)
                                decision = json.loads(plan["decision"])
                                decision["lines"][0].update(qty=2, target=2, goods_ceiling=16000)
                                db.execute("UPDATE stock_plan SET decision=? WHERE id=?", (json.dumps(decision), ident))

                        def graded(quote):
                            first = quote["units"][0]
                            first["grade"] = grades[0]
                            if len(grades) == 2:
                                quote["units"].append(dict(first, unit="u-" + "2" * 12, grade=grades[1]))
                                quote["goods"] *= 2
                                quote["total"] *= 2
                                quote["pay"]["wei"] = str(quote["total"] * public["COIN"])

                        market.changed_quote = graded
                        response = execute(stock, db, market)
                        intent = sales.one(db, "SELECT * FROM stock_intent WHERE plan_id=?", ident)
                        assert market.quotes == 1
                        if not want_pay:
                            assert response["status"] == intent["state"] == "no_purchase", response
                            assert market.fixture.sends == 0 and intent["quote"] is None
                            audit = sales.one(db, "SELECT summary FROM stock_audit WHERE event='wholesale_declined_without_payment' AND reference=?",
                                              intent["id"])
                            assert response["reason"] == reason and json.loads(audit["summary"])["reason"] == reason
                            continue

                        assert response["status"] == "paid_pending_confirmation", response
                        assert intent["state"] == "paid" and market.fixture.sends == 1
                        if grades == ("C",) and profile_version == 1:
                            profile_path.write_text(json.dumps(dict(schema="r4-c-clearance-profile.v2", enabled=True,
                                                                     cost_recovery_bps=5000)))
                            market.acknowledge = True
                            ledger = old["ledger"]
                            with patch.dict(src, ancestors=lambda _: (old, prior), profile=lambda *_: False), \\
                                 patch.dict(old, Market=lambda _: market,
                                            ledger=lambda wallet: ledger(wallet, market.fixture.db_path)):
                                assert src["run"]({"action": "reconcile"}, kit)["status"] == "same_quote_tx_confirm_pending"
                                with patch.object(src["time"], "time", return_value=now+16):
                                    assert src["run"]({"action": "reconcile"}, kit)["status"] == "arrived"
                            assert market.inv["units"][0]["grade"] == "C" and market.fixture.sends == 1
                            assert sales.one(db, "SELECT state FROM stock_intent WHERE id=?", intent["id"])[0] == "arrived"

"""


def test(run, kit):
    owner = run.__globals__
    src = owner["load_previous"]()
    raw = BASE_TEST.read_bytes()
    assert sha256(raw).hexdigest() == TEST_SHA
    source = raw.decode("utf-8")
    assert source.count(SCENARIOS) == 1 and source.count(SUPPLY_QTY) == 1
    source = source.replace(SCENARIOS, EXERCISE + SCENARIOS, 1)
    source = source.replace(SUPPLY_QTY, "            assert request['qty'] in (1, 2)", 1)
    namespace = {}
    exec(compile(source, str(BASE_TEST), "exec"), namespace)
    # The fixture rotates profiles in per-scenario directories; use the verified SDK copy of the binder.
    original = owner["ISSUER"]
    owner["ISSUER"] = original.absolute()
    try:
        result = namespace["test"](src["run"], kit)
    finally:
        owner["ISSUER"] = original
    return {"original": result, "liquidity_and_legacy_ab_accepted": True,
            "clearance_blocks_new_c_at_pre_payment": True, "legacy_mixed_and_invalid_liquidity_mixed_pay_zero": True,
            "already_paid_c_reconciled_under_clearance": True, "v1_and_missing_profile_keep_existing_purchases": True}
