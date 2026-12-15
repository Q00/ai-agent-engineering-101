"""Scratch integration test, using the reviewed sales bundle; never open a wallet or a network socket."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock, patch

SALES = "7f437cd054100cfc846fa64d3d863c89bba7bebeae4db6053765dc7a18565eae"
SKU = "G1234abcd"
ITEM = "동서 둥굴레차 50T 60g"


def deny_network(event, _args):
    if event.startswith("socket."):
        raise AssertionError("network disabled in checkout fixture")


def child():
    import forge_runner as runner
    import urllib.request
    sys.addaudithook(deny_network)
    stock = [{"sku": SKU, "grade": "B", "name": ITEM, "unit": f"fixture-{i}", "kind": "food",
              "list_price": 3248, "cost": 2700, "hours_left": 72, "cert": "fixture"} for i in range(2)]
    def sign(kit, payload, role):
        assert kit.waiting_manager is True and payload["price"] == 3248 and role == "shop"
        with open("logs/sales_choices/fixture-sign-count", "a") as f:
            f.write("1\n")
        return "eyJmaXh0dXJl.bW9jaw.Zml4dHVyZQ"
    with patch.object(urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(json.dumps(stock).encode())), \
            patch.object(runner.Kit, "sign_jwt", sign):
        runner.main()


def verify(kit_dir, project, *, additional_check=None):
    import agent_kit as kit
    import tool_versions
    sales = tool_versions.read_version(project / "tools", "sales_handler")
    assert sales.bundle_sha == SALES
    sys.addaudithook(deny_network)
    with tempfile.TemporaryDirectory(prefix="confirmed-turn-test-") as td:
        root = Path(td)
        name = "sales_handler"
        d = root / "tools" / name
        d.mkdir(parents=True)
        files = sales.as_bytes()
        for n, b in files.items():
            (d / n).write_bytes(b)
        (d / "forge.json").write_bytes(tool_versions.canonical(dict(tool=name, version=sales.version,
                                       sha256={n: hashlib.sha256(b).hexdigest() for n, b in files.items()})))
        (root / "logs").mkdir()
        # Child runs the real candidate runner with only inventory and signing replaced.
        # Python isolated mode omits the script directory, so make fixture imports explicit.
        wrapper = root / "fixture_child.py"
        wrapper.write_text(f"import sys,runpy\nsys.path.insert(0,{str(kit_dir)!r})\n"
                           f"runpy.run_path({str(Path(__file__).resolve())!r})['child']()\n", encoding="utf-8")
        signer = Mock()
        signer.grant.return_value = None
        ctx = dict(tokens={"shop": "fixture"}, addresses={}, shop_url="https://fixture.invalid",
                   name="fixture", market="https://fixture.invalid", signer=signer)
        with patch.object(kit, "RUNNER", wrapper), patch.object(kit, "log", lambda *_: None):
            tb = kit.Toolbox(root, ctx, rescan_interval=0)
            assert not tb.warnings and tb.handler("a2a") == name
            mind = kit.Mind(root, {}, None, tb, ctx, ["shop"])
            count_file = root / "logs/sales_choices/fixture-sign-count"
            count = lambda: len(count_file.read_text().splitlines()) if count_file.exists() else 0
            info = tb.run(name, "call", {"text": ITEM + " 재고 있나요?"}, handler_kind="a2a")
            assert info["result"] == {"defer": True} and count() == 0
            ev = kit.Event("a2a", "fixture", ITEM + " B등급 3,248크레딧으로 한 통 결제서 부탁합니다.",
                           task="fixture-task")
            ev.claim = "fixture-buyer"
            ev.reply_by = time.monotonic() + 60
            mind.deliver(ev)
            args = dict(task_id=ev.task, sku=SKU, grade="B", quantity=1, price=3248)
            wait = mind.waiting_customers()
            issued = mind._sales_call(name, args, wait)
            assert issued.get("checkout_ref") and count() == 1, issued.get("error", "not issued")
            duplicate = mind._sales_call(name, args, wait)
            assert duplicate["ok"] is False and count() == 1
            assert mind.reply(dict(to=ev.id, text="모의 결제서입니다.", checkout_ref=issued["checkout_ref"])) == "sent"
            assert ev.answer["data"]["price"] == 3248 and ev.answer["data"]["sku"] == SKU
            assert not mind._sales_call(name, args, wait)["ok"] and count() == 1
            assert not signer.revoke.called
            extra = additional_check(root, tb, mind, kit, count) if additional_check else {}
    return dict(passed=True, stock_inquiry_signatures=0, purchase_signatures=1, duplicate_extra=0,
                closed_turn_extra=0, attached_price=3248, live_wallet_calls=0, sales_bundle=SALES, **extra)
