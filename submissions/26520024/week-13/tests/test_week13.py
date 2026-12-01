import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import mock_payment as M  # noqa: E402
import record as R  # noqa: E402
import trade as T  # noqa: E402
import verify as V  # noqa: E402

SAMPLE = HERE / "negotiation.sample.json"


def mandate(tmp_path, **changes):
    m = dict(json.loads((HERE / "mandate.json").read_text(encoding="utf-8")), **changes)
    p = tmp_path / "mandate.json"
    p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return p


def test_a_trade_runs_from_negotiation_to_event_and_verifies(tmp_path):
    path, result = T.run(SAMPLE, mandate(tmp_path), tmp_path)
    assert result == "settled"
    ok, bad = V.verify(path)
    assert not bad and len(ok) == 7
    rows = R.read(path)
    assert [e["type"] for e in rows] == ["negotiation", "agreement", "contract", "routing", "settlement", "event", "run"]
    st = next(e["data"] for e in rows if e["type"] == "settlement")
    assert st["balances_after"] == {"user": -17500, "seller": 16975, "platform": 525} and st["sum_of_entries"] == 0


def test_over_the_limit_asks_a_person_and_a_no_settles_nothing(tmp_path):
    path, result = T.run(SAMPLE, mandate(tmp_path, auto_limit=10000), tmp_path, confirm="y")
    routing = next(e["data"] for e in R.read(path) if e["type"] == "routing")
    assert result == "settled" and routing["decision"] == "confirm" and routing["confirmation"]["answer"] == "y"
    assert not V.verify(path)[1]
    out = tmp_path / "no"
    path, result = T.run(SAMPLE, mandate(tmp_path, auto_limit=10000), out, confirm="n")
    assert result == "rejected" and not [e for e in R.read(path) if e["type"] in ("settlement", "event")]
    assert not V.verify(path)[1]


def test_a_blocked_seller_is_refused(tmp_path):
    path, result = T.run(SAMPLE, mandate(tmp_path, blocked=["정직한 Daintlab마트"]), tmp_path)
    assert result == "rejected" and R.read(path)[-1]["state"] == "rejected"


def test_a_refund_adds_reversing_entries_and_deletes_nothing(tmp_path):
    path, _ = T.run(SAMPLE, mandate(tmp_path), tmp_path)
    before = path.read_text(encoding="utf-8")
    check = T.refund(path)
    after = path.read_text(encoding="utf-8")
    assert after.startswith(before) and check.endswith("True")           # the settled lines are still there, unchanged
    rows = R.read(path)
    led = T.ledger_of(rows)
    assert len(led.entries) == 6 and sum(e["delta"] for e in led.entries) == 0
    assert T.balances(led) == {"user": 0, "seller": 0, "platform": 0} and rows[-1]["state"] == "refunded"
    ok, bad = V.verify(path)
    assert not bad and len(ok) == 10
    try:
        T.refund(path)                                                   # a refunded trade cannot be refunded again
        assert False
    except ValueError:
        pass


def test_a_changed_record_does_not_verify(tmp_path):
    path, _ = T.run(SAMPLE, mandate(tmp_path), tmp_path)
    for old, new in (('"total": 17500', '"total": 7500'), ('"delta": 16975', '"delta": 17500'), ('"fee": 525', '"fee": 0')):
        copy = tmp_path / "changed.jsonl"
        shutil.copy(path, copy)
        text = copy.read_text(encoding="utf-8")
        assert old in text
        copy.write_text(text.replace(old, new, 1), encoding="utf-8")
        assert V.verify(copy)[1], old


def test_the_contract_is_not_changed_by_the_payment_layer(tmp_path):
    path, _ = T.run(SAMPLE, mandate(tmp_path), tmp_path)
    wrapper = next(e["data"] for e in R.read(path) if e["type"] == "contract")
    snapshot = json.dumps(wrapper, sort_keys=True, ensure_ascii=False)
    led = M.Ledger()
    M.route_payment(wrapper, json.loads((HERE / "mandate.json").read_text(encoding="utf-8")))
    M.settle_and_receipt(led, wrapper)
    assert json.dumps(wrapper, sort_keys=True, ensure_ascii=False) == snapshot


def test_an_agreement_that_was_never_said_is_refused(tmp_path):
    neg = json.loads(SAMPLE.read_text(encoding="utf-8"))
    neg["agreement"]["total"] = 9000
    p = tmp_path / "neg.json"
    p.write_text(json.dumps(neg, ensure_ascii=False), encoding="utf-8")
    try:
        T.run(p, mandate(tmp_path), tmp_path)
        assert False
    except ValueError as e:
        assert "never said" in str(e)
