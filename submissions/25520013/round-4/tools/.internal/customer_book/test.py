def test(run, kit):
    from unittest.mock import patch

    ns = run.__globals__
    at = 1797040000
    ours = ns["our_shop"]
    assert ours({"shop": "lee-sungsoo"})
    plain = {
        "seq": 1,
        "ts": at,
        "kind": "settle",
        "data": {"order": "o1", "buyer": "A", "shop": "https://<shop-public-url>:8443", "sku": "S1"},
    }
    sealed = {
        "seq": 2,
        "ts": at + 60,
        "kind": "settle",
        "data": {"order": "o2", "shop": "https://<shop-public-url>:8443/", "sealed": "verified-proof"},
    }
    outsider = {
        "seq": 3,
        "ts": at + 120,
        "kind": "settle",
        "data": {"order": "o3", "buyer": "B", "shop": "<shop-public-url>.other.test", "sku": "S1"},
    }
    private_data = {"buyer": "A", "sku": "S2"}

    def verify(event, reply):
        if event != sealed or reply != private_data:
            raise ValueError("private proof mismatch")
        return {**event, "data": {**event["data"], **reply}}

    state = {"cursor": 0, "ledger_at": None, "orders": {}, "hist": {}, "pending": {}}
    ns["ingest_events"](state, [sealed, plain, outsider, plain], ours)
    assert state["cursor"] == 3 and state["ledger_at"] == at + 120
    assert state["hist"]["A"] == [[at, 1, "S1"]]
    assert len(state["pending"]) == 1
    ns["ingest_events"](state, [plain, sealed, outsider], ours)
    assert state["hist"]["A"] == [[at, 1, "S1"]]
    helpers = {"is_ours": ours, "verify": verify}
    with patch.dict(ns, {"run_path": lambda _: helpers}):
        invalid = run.native(
            {
                "dry": True,
                "fixture": {
                    "old": state,
                    "now": at + 121,
                    "events": [plain, sealed],
                    "proofs": {"2": {}},
                },
            },
            kit,
        )
        assert invalid["buyers"]["A"]["our_n"] == 1 and invalid["pending_sealed"] == 1
        valid = run.native(
            {
                "dry": True,
                "fixture": {
                    "old": state,
                    "now": at + 121,
                    "events": [plain, sealed],
                    "proofs": {"2": private_data},
                },
            },
            kit,
        )
        assert valid["buyers"]["A"]["our_n"] == 2 and valid["pending_sealed"] == 0
        assert valid["last_purchase_at"] == at + 60 and valid["ledger_at"] == at + 120
        assert (
            valid["summary"]["our_buyers"] == 1
            and valid["summary"]["repeat_buyers"] == 1
        )
        replay = run.native(
            {
                "dry": True,
                "fixture": {
                    "old": state,
                    "now": at + 121,
                    "events": [plain, sealed, outsider],
                    "proofs": {"2": private_data},
                },
            },
            kit,
        )
        assert replay == valid and "B" not in replay["buyers"]
    return (
        "incremental ledger replay, authenticated late sealed proof, single buyer count"
    )
