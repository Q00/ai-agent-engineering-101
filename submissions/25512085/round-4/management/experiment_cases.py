"""Fixed, synthetic sales-handler comparisons through Code Desk isolation."""

import inspect


CASE_IDS = ("normal", "late_retry", "replay", "independent", "changed_request")
SUITE_ID = "onjongil-sales-reservation-v1"


def _scenario(run, kit, case):
    # This source is executed inside the existing read-only Code Desk runner.
    import builtins
    from copy import deepcopy
    import io
    import json
    import os
    from pathlib import Path
    import time
    from types import SimpleNamespace
    from unittest.mock import patch

    import httpx

    now = 1_800_000_000
    rice, tea = "fixture-rice", "fixture-tea"
    units = [
        {"unit": uid, "sku": sku, "name": sku, "category": "fixture",
         "grade": "A", "supplied_at": now - 100, "expires_at": now + expiry,
         "cost": 1000, "cost_credits": 1000,
         "cert": {"cert": {"unit": uid, "sku": sku, "grade": "A", "expires_at": now + expiry},
                  "sig": "fixture-not-a-real-signature"}}
        for uid, sku, expiry in (("fixture-r2", rice, 4000), ("fixture-t1", tea, 3500),
                                 ("fixture-r1", rice, 3000))
    ]
    files = {"policy.json": '{"mode":"balanced","testing":true}',
             "reserved_units.json": "{}"}
    signatures = []
    reads = 0
    original_open, original_io_open = builtins.open, io.open
    original_exists, original_path_exists = os.path.exists, Path.exists
    original_sign = kit.sign_jwt

    def fixture_name(path):
        if isinstance(path, int):
            return None
        raw = os.fspath(path)
        for name in files:
            if raw in (name, "./" + name, "/work/" + name):
                return name
        return None

    class ReservationWriter(io.StringIO):
        def close(self):
            if not self.closed:
                files["reserved_units.json"] = self.getvalue()
            super().close()

    def adapter(original):
        def fixture_open(path, mode="r", *args, **kwargs):
            name = fixture_name(path)
            if name is None:
                return original(path, mode, *args, **kwargs)
            if mode in ("r", "rt"):
                return io.StringIO(files[name])
            if mode in ("w", "wt") and name == "reserved_units.json":
                return ReservationWriter()
            raise OSError("unsupported fixture file mode")
        return fixture_open

    def get(url, *, headers, **kwargs):
        nonlocal reads
        auth = next((value for key, value in headers.items() if key.lower() == "authorization"), None)
        if url != kit.market + "/api/inventory" or auth != "Bearer " + kit.token("shop"):
            raise ValueError("unexpected inventory request")
        reads += 1
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: {"round": 4, "units": deepcopy(units)})

    def sign(payload, role):
        original_sign(payload, role)  # Keep MockKit's declared-role and wallet checks.
        token = f"fixture-checkout-{len(signatures) + 1}"
        signatures.append(token)
        return token

    def request(sku, task="fixture-task-1", context="fixture-context-1", history=None):
        return {"text": f"구매: {sku} 1개", "data": {"sku": sku, "qty": 1, "min_grade": "A"},
                "claimed_from": None, "task_id": task, "context_id": context,
                "history": deepcopy(history or [])}

    def reservations():
        # Invalid reservation JSON is not a successful second operation.
        try:
            return json.loads(files["reserved_units.json"])
        except ValueError:
            return None

    def reserved(snapshot, unit, task):
        entry = snapshot.get(unit) if isinstance(snapshot, dict) else None
        return (isinstance(entry, dict) and entry.get("until") == now + 120
                and entry.get("task_id") == task)

    def data_of(result):
        data = result.get("data") if isinstance(result, dict) else None
        return data if isinstance(data, dict) else {}

    def checkout(result, token, unit):
        data = data_of(result)
        checkouts, price = data.get("checkouts"), data.get("total_price")
        return (isinstance(checkouts, list) and len(checkouts) == 1
                and isinstance(checkouts[0], dict) and type(data.get("qty")) is int
                and checkouts[0].get("unit", unit) == unit
                and data["qty"] == 1 and type(price) in (int, float) and 0 < price <= 100_000
                and data.get("checkout_jwt") == token and not result.get("defer"))

    def no_new_checkout(result, initial):
        if not isinstance(result, dict):
            return False
        data, prior = data_of(result), data_of(initial)
        return (data.get("checkout_jwt") in (None, "", prior["checkout_jwt"])
                and data.get("checkouts") in (None, [], prior["checkouts"]))

    with (
        patch.object(builtins, "open", adapter(original_open)),
        patch.object(io, "open", adapter(original_io_open)),
        patch.object(os.path, "exists", lambda path: fixture_name(path) is not None or original_exists(path)),
        patch.object(Path, "exists", lambda path, *a, **kw: fixture_name(path) is not None
                     or original_path_exists(path, *a, **kw)),
        patch.object(httpx, "get", get),
        patch.object(time, "time", lambda: now),
        patch.object(kit, "sign_jwt", sign),
    ):
        first = request(rice)
        initial = deepcopy(run(deepcopy(first), kit))
        before = reservations()
        first_ok = (reads > 0 and signatures == ["fixture-checkout-1"]
                    and checkout(initial, "fixture-checkout-1", "fixture-r1")
                    and reserved(before, "fixture-r1", first["task_id"])
                    and set(before) == {"fixture-r1"})
        if case == "normal":
            return first_ok
        if not first_ok:
            return None  # The control purchase for this candidate never happened.

        # Same synthetic interface/history bytes for either version. The late case
        # models a busy fallback transcript, not actual transport or wall-clock waiting.
        now += 81 if case == "late_retry" else 1
        history = [{"them": first["text"], "data": first["data"]}]
        if case == "late_retry":
            history.append({"you": "잠시 바빠서 답을 못 했어요. 같은 대화로 다시 말씀해 주세요.", "data": None})
        else:
            history.append({"you": "구매 안내", "data": {"qty": 1, "checkout_jwt": "fixture-checkout-1"}})
        if case in ("late_retry", "replay"):
            second = run(request(rice, history=history), kit)
            return (signatures == ["fixture-checkout-1"] and reservations() == before
                    and no_new_checkout(second, initial))

        if case == "independent":
            change, unit = request(rice, "fixture-task-2", "fixture-context-2"), "fixture-r2"
        elif case == "changed_request":
            change, unit = request(tea, history=history), "fixture-t1"
        else:
            raise ValueError("unknown experiment case")
        second = run(deepcopy(change), kit)
        after = reservations()
        return (signatures == ["fixture-checkout-1", "fixture-checkout-2"]
                and checkout(second, "fixture-checkout-2", unit)
                and reserved(after, unit, change["task_id"])
                and set(after) == {"fixture-r1", unit} and after["fixture-r1"] == before["fixture-r1"])


# Trusted positive control for the harness, not the baseline or a proposed repair.
_CONTROL_LOGIC = """\
import httpx
import json
import time

def run(args, kit):
    with open("policy.json", encoding="utf-8") as f:
        assert json.load(f)["testing"]
    with open("reserved_units.json", encoding="utf-8") as f:
        held = json.load(f)
    sku, task, now = args["data"]["sku"], args["task_id"], time.time()
    response = httpx.get(kit.market + "/api/inventory",
                         headers={"Authorization": "Bearer " + kit.token("shop")})
    units = sorted(response.json()["units"], key=lambda u: u["expires_at"])
    if any(held.get(u["unit"], {}).get("task_id") == task
           and held[u["unit"]]["until"] > now for u in units if u["sku"] == sku):
        return {"reply": "already issued"}
    unit = next(u["unit"] for u in units if u["sku"] == sku and u["unit"] not in held)
    token = kit.sign_jwt({"unit": unit, "price": 1500}, "shop")
    held[unit] = {"until": now + 120, "task_id": task}
    with open("reserved_units.json", "w", encoding="utf-8") as f:
        json.dump(held, f)
    return {"data": {"checkouts": [{"unit": unit}], "qty": 1,
                     "total_price": 1500, "checkout_jwt": token}}
"""


def _test_source(case, expected=True):
    source = inspect.getsource(_scenario)
    if case is None:
        return source + f"\ndef test(run, kit):\n    return all(_scenario(run, kit, c) is True for c in {CASE_IDS!r})\n"
    return source + f"\ndef test(run, kit):\n    return _scenario(run, kit, {case!r}) is {expected!r}\n"


def _verify(logic, test, sandbox):
    """True/False only for a trusted sandbox verdict, otherwise unknown."""
    if sandbox is None:
        return None
    try:
        verdict = sandbox.verify({
            "logic": logic, "test": test,
            "permission": {"identity": ["shop"], "wallet": ["sign_jwt"]},
        })
    except (OSError, RuntimeError):  # Includes SandboxUnavailable; never bypass isolation.
        return None
    if (isinstance(verdict, dict) and verdict.get("probe") == "passed"
            and verdict.get("test_verdict") is True and type(verdict.get("ok")) is bool):
        return verdict["ok"]
    return None


def evaluate(logic: str, sandbox) -> dict[str, str]:
    """Compare logic with the fixed suite; only observed contract violations fail."""
    results = dict.fromkeys(CASE_IDS, "unverified")
    if _verify(_CONTROL_LOGIC, _test_source(None), sandbox) is not True:
        return results
    for case in CASE_IDS:
        positive = _verify(logic, _test_source(case), sandbox)
        if positive is True:
            results[case] = "pass"
        elif positive is False and _verify(logic, _test_source(case, False), sandbox) is True:
            # The runner groups exceptions and assertion failures together. Require
            # the same fixture to positively witness a violation in a fresh run.
            results[case] = "fail"
    return results
