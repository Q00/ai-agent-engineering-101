"""Trusted test fixture. Its source runs inside a networkless Code Desk test, not in the shop."""


def scenario(run, kit, case, worker):
    import builtins
    import copy
    import json
    import time
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch
    import httpx

    sku, task = "GMock42", "mock-order"
    clock = 1_800_000_000
    ids = ("mock-1", "mock-2", "mock-3")
    grades = ("B", "A", "A") if case == "grade" else ("A", "A", "A")
    units = [{"unit": name, "sku": sku, "name": "모의 상품", "grade": grades[i],
              "expires_at": clock + 4000 + i * 500, "cost": 1000,
              "cert": {"unit": name, "synthetic": True}} for i, name in enumerate(ids)]
    shared = Path("/review/store")
    ready = Path(f"/review/ready{worker}")
    peer = Path(f"/review/ready{1-worker}")
    output = Path(f"/review/obs{worker}")
    real_open, real_sign = builtins.open, kit.sign_jwt
    issued = {}
    reads = 0

    def replace(path, data):
        with real_open(path, "r+", encoding="utf8") as f:
            f.seek(0)
            f.write(data)
            f.truncate()

    def read_state():
        with real_open(shared, encoding="utf8") as f:
            return json.load(f)

    def open_mock(path, mode="r", *a, **kw):
        # The preallocated fixture file behaves like the shop's JSON file, not like a DB with extra locks.
        if str(path) not in ("reserved_units.json", "./reserved_units.json", "/work/reserved_units.json"):
            return real_open(path, mode, *a, **kw)
        if mode in ("r", "rt"):
            return real_open(shared, "r", *a, **kw)
        if mode in ("w", "wt"):
            f = real_open(shared, "r+", *a, **kw)
            f.truncate(0)
            return f
        raise ValueError("unknown fixture file mode")

    def get(url, *, headers, **kwargs):
        nonlocal reads
        if url != kit.market + "/api/inventory" or headers.get("authorization", headers.get("Authorization")) != "Bearer " + kit.token("shop"):
            raise ValueError("unexpected mock request")
        reads += 1
        if case == "concurrent":
            time.sleep(0.09)  # ordinary fixed stub service latency, NOT a hook into reservation reads/writes
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"units": copy.deepcopy(units)})

    def sign(payload, role):
        real_sign(payload, role)  # Checks declared mock permissions only.
        key = f"dummy-{worker}-{len(issued)+1}"
        issued[key] = copy.deepcopy(payload)
        return key

    def request(qty, grade, history):
        return {"text": f"모의 상품 {qty}개 {grade}등급", "data": {"sku": sku, "qty": qty, "min_grade": grade},
                "task_id": task, "context_id": "mock-conversation", "claimed_from": None, "history": history}

    def ticket_info(result):
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, dict) or not data.get("checkouts") and not data.get("checkout_jwt"):
            return [], 0, 0
        rows = data.get("checkouts", [data])
        keys, mask, total = [], 0, 0
        if not isinstance(rows, list) or not 1 <= len(rows) <= 3:
            return [], -1, -1
        for row in rows:
            key = row.get("checkout_jwt") if isinstance(row, dict) else None
            pay = issued.get(key, {}) if isinstance(key, str) else {}
            name = row.get("unit") if isinstance(row, dict) else None
            if (name not in ids or pay.get("unit") != name or pay.get("task") != task or pay.get("item") != sku or
                    pay.get("claim") != grades[ids.index(name)] or row.get("grade") != pay.get("claim") or
                    type(row.get("price")) is not int or not 0 < row["price"] <= 100_000 or
                    pay.get("price") != row["price"] or key in keys or mask & (1 << ids.index(name))):
                return [], -1, -1
            keys.append(key)
            total += row["price"]
            mask |= 1 << ids.index(name)
        if (type(data.get("qty")) is not int or data["qty"] != len(keys) or total != data.get("total_price")
                or "checkout_jwt" in data and (len(keys) != 1 or data["checkout_jwt"] != keys[0])):
            return [], -1, -1
        return keys, mask, len(keys)

    def mask_of(held):
        if not isinstance(held, dict):
            raise ValueError("invalid mock state")
        mask = 0
        for name, entry in held.items():
            if name not in ids or not isinstance(entry, dict) or not isinstance(entry.get("until"), (int, float)):
                raise ValueError("unknown fixture reservation")
            if entry["until"] > clock:
                if entry.get("task_id") != task:
                    raise ValueError("wrong mock owner")
                mask |= 1 << ids.index(name)
        return mask

    with (patch.object(builtins, "open", open_mock), patch.object(httpx, "get", get),
          patch.object(kit, "sign_jwt", sign), patch.object(time, "time", lambda: clock)):
        grade = "B" if case == "grade" else "A"
        initial = request(1, grade, [])
        if case == "concurrent":
            replace(ready, "1")
            deadline = time.monotonic() + 3
            while peer.read_text(encoding="ascii") != "1":
                if time.monotonic() >= deadline:
                    raise RuntimeError("both mock workers were not ready")
                time.sleep(0.005)
            start = time.monotonic_ns()
            reply = run(initial, kit)
            end = time.monotonic_ns()
            _, mask, count = ticket_info(reply)
            obs = {"start": start, "end": end, "reads": reads, "signed": len(issued), "delivered": count,
                   "mask": mask, "handled": isinstance(reply, dict) and not reply.get("defer", False)}
        else:
            first = run(copy.deepcopy(initial), kit)
            keys, first_mask, n = ticket_info(first)
            held = read_state()
            initial_ok = (reads == 1 and len(issued) == n == 1 and first_mask == mask_of(held) == 1
                          and held[ids[0]]["until"] == clock + 120)
            clock += 10
            # Replay the actual tool interface, not a real customer or credential.
            history = [{"them": initial["text"], "data": initial["data"]},
                       {"you": "아직 안내받지 못했습니다." if case == "recovery" else "모의 구매 안내",
                        "data": None if case == "recovery" else copy.deepcopy(first.get("data"))}]
            reply = run(request(2 if case == "qty" else 1, "A", history), kit)
            newkeys, newmask, delivered = ticket_info(reply)
            endstate = read_state()
            message = reply.get("reply", "") if isinstance(reply, dict) else ""
            confirm = (isinstance(reply, dict) and reply.get("state") == "input_required" and isinstance(message, str)
                       and all(s in message for s in ("변경", "확인")) and "오류" not in message)
            obs = {"initial_ok": initial_ok, "signed": len(issued), "same_ticket": n == delivered == 1 and keys == newkeys,
                   "same_state": held == endstate, "mask": newmask, "delivered": delivered,
                   "held": mask_of(endstate), "confirm": confirm}
    # Only finite booleans/counts, fixture slot bit masks and timing. Never persist model output, input, or a token.
    replace(output, json.dumps(obs, separators=(",", ":")))
    return True
