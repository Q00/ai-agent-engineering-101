"""Offline fixture: real Mind, toolbox and verified child; synthetic inventory and signer."""
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[2]
KIT = BASE / "kit"
TOOL = BASE / "tools" / "sales_handler"
SKU = "G1234abcd"


def offline(event, args):
    if event.startswith("socket."):
        raise AssertionError("network disabled")


def child():
    import forge_runner
    import urllib.request
    sys.addaudithook(offline)

    def sign(kit, payload, role):
        assert kit.waiting_manager and role == "shop"
        with open("logs/sales_choices/signatures", "a") as f:
            f.write(payload["id"] + "\n")
        return "eyJmaXh0dXJl.bW9jaw." + payload["id"]

    with patch.object(urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(Path("stock").read_bytes())), \
            patch.object(forge_runner.Kit, "sign_jwt", sign):
        forge_runner.main()


def verify(root):
    import agent_kit as kit
    import tool_versions as versions
    sys.addaudithook(offline)
    name = "sales_handler"
    t = root / "tools" / name
    t.mkdir(parents=True)
    (root / "logs").mkdir()
    permission = """name: sales_handler
description: local fixture
permission:
  network: [market.ourolabs.ai]
  write: [reserved_units.json, reserved_units.json.tmp, logs/checkout_audit.jsonl, logs/sales_choices]
  identity: [shop]
  wallet: [sign_jwt]
  timeout: 20
  handles: [a2a]
version: 90
"""
    (t / "permission.yml").write_text(permission, encoding="utf-8")
    for f in ("logic.py", "test.py"):
        (t / f).write_bytes((TOOL / f).read_bytes())
    (t / "forge.json").write_bytes(versions.canonical(dict(tool=name, version=90, sha256={
        f: versions.digest((t/f).read_bytes()) for f in versions.FILES})))
    wrapper = root / "child.py"
    wrapper.write_text(f"import sys, runpy\nsys.path.insert(0, {str(KIT)!r})\n"
                       f"runpy.run_path({__file__!r})['child']()\n", encoding="utf-8")
    ctx = dict(tokens={"shop":"fixture"}, addresses={}, shop_url="https://shop.invalid", name="fixture",
               market="https://market.ourolabs.ai", signer=Mock())
    ctx["signer"].grant.return_value = None
    stock = [dict(unit=u, sku=SKU, grade="B", kind="food", cost=2700, list_price=3248,
                  hours_left=72, cert="fixture") for u in ("unit-A","unit-B")]
    inventory = root / "stock"
    inventory.write_text(json.dumps(stock))
    counts = root / "logs/sales_choices/signatures"
    count = lambda: len(counts.read_text().splitlines()) if counts.exists() else 0
    with patch.object(kit, "RUNNER", wrapper), patch.object(kit, "log", lambda *a: None):
        tb = kit.Toolbox(root, ctx, rescan_interval=0)
        assert not tb.warnings
        mind = kit.Mind(root, {}, None, tb, ctx, ["shop"])

        def turn(args, task="order", buyer="buyer", text="fixture"):
            ev = kit.Event("a2a", "fixture", text, task=task)
            ev.claim = buyer
            mind.deliver(ev)
            result = mind._sales_call(name, dict(args, to=ev.id), [ev])
            assert '"checkout_jwt":' not in json.dumps(result) and "eyJmaXh0dXJl." not in json.dumps(result)
            ref = result.get("checkout_ref")
            if result.get("result", {}).get("quote"):
                assert not ref and args["mode"] == "quote"
                mind.finish_customer_wait(ev)
                return result["result"]["quote"]
            if not ref:
                assert result.get("ok") is False, result
                mind.finish_customer_wait(ev)
                return None
            assert mind.reply(dict(to=ev.id, text="fixture", checkout_ref=ref)) == "sent"
            return ev.answer["data"]

        buy = dict(sku=SKU, grade="B", quantity=1, price=3248)
        retry = dict(reissue=True)
        quote = dict(mode="quote", sku=SKU, grade="B")
        grants = ctx["signer"].grant.call_count
        normal = turn(quote, text="가격만 알려 주세요. 결제서 보내지 마세요.")
        assert normal == dict(sku=SKU, grade="B", quantity=1, price=3248)
        assert ctx["signer"].grant.call_count == grants and count() == 0
        assert not (root/"reserved_units.json").exists() and not (root/"logs/sales_choices").exists()
        assert turn(dict(sku=SKU, grade="B")) is None
        assert turn(dict(buy, price=3247)) is None
        regular = root / "app/market-control/regular_buyers.json"
        regular.parent.mkdir(parents=True)
        regular.write_text('{"buyer":1}')
        assert turn(quote)["price"] == 3151
        assert turn(buy) is None and count() == 0
        regular.write_text("{}")

        with (root / "logs/sales_choices/checkout.lock").open("a+b") as lock:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert turn(buy) is None and count() == 0

        first = turn(buy)
        assert first and first["unit"] == "unit-A" and first["price"] == 3248 and count() == 1
        assert turn(buy) == first and turn(retry) == first and count() == 1
        assert turn(retry, task="other") is None and turn(retry, buyer="other") is None
        mind.checkout_cache.clear()  # Restart: no signing while the old checkout is valid.
        assert turn(retry) is None and count() == 1

        # Move only the fixture reservation and order clock past expiry.
        path, = (root / "logs/sales_choices").glob("*.json")
        old = json.loads(path.read_bytes())
        old["until"] = int(time.time()) - 1
        path.write_text(json.dumps(old))
        book = root / "reserved_units.json"
        book.write_text("{}")
        assert turn(buy) is None
        inventory.write_text(json.dumps(stock[1:]))
        assert turn(retry) is None
        inventory.write_text(json.dumps(stock))
        book.write_text(json.dumps({"unit-A":{"until":time.time()+120,"buyer":"other","task":"other"}}))
        assert turn(retry) is None
        book.write_text("{}")
        regular.write_text('{"buyer":1}')
        assert turn(retry) is None and count() == 1
        regular.write_text("{}")
        renewed = turn(retry)
        assert renewed and renewed["unit"] == first["unit"] and renewed["price"] == first["price"]
        assert renewed["checkout_jwt"] != first["checkout_jwt"] and turn(retry) == renewed and count() == 2
        assert kit.mk_read(book, {}).keys() == {"unit-A"}
        # A directory at the ledger temp path simulates an unwriteable reservation.
        (root / "reserved_units.json.tmp").mkdir()
        assert turn(buy, task="new", buyer="other") is None and count() == 2
        (root / "reserved_units.json.tmp").rmdir()
        regular.write_text('{"regular-fixture":1}')
        priced = turn(quote, task="discount", buyer="regular-fixture")
        assert priced["price"] == 3151 and count() == 2
        charged = turn(priced, task="discount", buyer="regular-fixture")
        assert charged["price"] == priced["price"] and count() == 3
        print("PASS: quotes=3248/3151, discounted_checkout=3151, quote_wallet_grants=0, quote_reservations=0, first=1, "
              "active_resend_extra=0, expired_same_unit=1, substitute=0, live_wallet=0")


if __name__ == "__main__":
    sys.path.insert(0, str(KIT))
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
