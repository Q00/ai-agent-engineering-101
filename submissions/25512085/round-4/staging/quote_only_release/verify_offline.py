"""Exercise the generated kit, real A2A turn/history code and verified subprocess offline."""
import asyncio
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from build_candidate import (
    KIT, LOGIC, TEST, STAGE, build, digest, git_bytes,
)

SKU = "G1234abcd"
BUYER = "fixture-regular"
ITEM = "테스트 둥굴레차"
JWT = "eyJmaXh0dXJl.bW9jaw.Zml4dHVyZQ"
QUOTE = re.compile(r"SKU (G[0-9a-f]{8}) / ([ABC])등급 / 1개 / ([0-9]+)원")
PERM = b"""name: sales_handler
version: 1
description: Fixture sales handler
permission:
  identity: [shop]
  wallet: [sign_jwt]
  network: [fixture.invalid]
  handles: [a2a]
  write: [reserved_units.json, reserved_units.json.tmp, logs, app/market-control]
"""


def deny_network(event, _args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise AssertionError(f"offline fixture disallows {event}")


def child(sign_path="logs/fake-signatures.jsonl"):
    import urllib.request
    import forge_runner as runner

    sys.addaudithook(deny_network)
    common = dict(sku=SKU, grade="B", name=ITEM, kind="food", list_price=5000, cost=2700)
    inventory = [
        dict(common, unit="held", hours_left=2, cert="held"),
        dict(common, unit="no-cert", hours_left=2, cert=None),
        dict(common, unit="too-old", hours_left=0.5, cert="too-old"),
        dict(common, unit="eligible", hours_left=72, cert="fixture"),
    ]

    def inventory_get(req, *, timeout):
        assert req.full_url == "https://fixture.invalid/api/inventory" and timeout == 8
        return io.BytesIO(json.dumps({"units": inventory}).encode("utf-8"))

    def sign(kit, payload, role):
        assert kit.waiting_manager and kit._cap == "synthetic-grant" and role == "shop"
        assert payload["unit"] == "eligible" and payload["cert"] == "fixture"
        with open(sign_path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload) + "\n")
        return JWT

    with patch.object(urllib.request, "urlopen", inventory_get), patch.object(runner.Kit, "sign_jwt", sign):
        runner.main()


def load_kit(candidate):
    sys.path.insert(0, str(STAGE.parents[1] / "kit"))
    sys.path.insert(0, str(candidate / "kit"))
    # Offline stub exposes only the tool usage statistics writer; no wallet package.
    market = ModuleType("market_kit")
    market.write_json = lambda path, data: path.write_text(json.dumps(data), encoding="utf-8")
    with patch.dict(sys.modules, {"maroo": ModuleType("maroo"), "market_kit": market}):
        spec = importlib.util.spec_from_file_location("candidate_agent_kit", candidate / KIT)
        kit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kit)
    return kit


def install_bundle(root, logic, test, version=1, permission=None):
    target = root / "tools/sales_handler"
    target.mkdir(parents=True, exist_ok=True)
    files = {"logic.py": logic, "test.py": test,
             "permission.yml": permission if permission is not None else PERM.replace(
                 b"version: 1", f"version: {version}".encode("ascii"))}
    for path, raw in files.items():
        (target / path).write_bytes(raw)
    (target / "forge.json").write_text(json.dumps({
        "tool": "sales_handler", "version": version,
        "sha256": {path: digest(raw) for path, raw in files.items()},
    }), encoding="utf-8")


def observation(messages):
    last = messages[-1]["content"]
    return json.loads(last.removeprefix("Observation: "))


class ScriptedModel:
    """No shared observations across turns; derive the issue args from customer-visible history."""
    def begin(self, kind, task):
        self.kind, self.task, self.step = kind, task, 0
        self.seen_quote = None

    def complete(self, messages):
        system, context = (msg["content"] for msg in messages[:2])
        if self.step == 0:
            assert "never guess" in system and "explicitly in customer-visible text" in system
            assert not any("Observation:" in msg["content"] for msg in messages)
            events = json.loads(context.rsplit("Messages waiting for you (answer with reply):\n", 1)[1])
            event, = events
            self.to = event["id"]
            args = dict(task_id=self.task, sku=SKU, grade="B", quantity=1)
            if self.kind == "quote":
                assert SKU in context and "earlier_in_this_conversation" not in event
                args["mode"] = "quote"
            else:
                previous = event["earlier_in_this_conversation"][-1]
                assert previous["data"] is None
                self.seen_quote = match = QUOTE.fullmatch(previous["you"])
                assert match and match[1] == SKU and "네, 그 가격에 구매합니다." in context
                args.update(mode="issue", sku=match[1], grade=match[2], price=int(match[3]))
            move = {"action": "sales_handler", "args": args}
        elif self.step == 1:
            result = observation(messages)
            args = dict(to=self.to, state="input_required")
            if self.kind in ("quote", "changed"):
                if self.kind == "changed":
                    assert result["ok"] is False and result["reconfirm"]
                    quote = result["quote"]
                    assert quote["price"] != int(self.seen_quote[3])
                else:
                    quote = result["result"]["quote"]
                    assert result["result"]["ok"] and "data" not in result["result"]
                args["text"] = f"SKU {quote['sku']} / {quote['grade']}등급 / 1개 / {quote['price']}원"
                if self.kind == "changed":
                    args["text"] += ". 이 가격을 다시 확인해 주세요."
            else:
                assert result["checkout_ref"] and JWT not in str(result)
                args.update(text="모의 결제서입니다.", checkout_ref=result["checkout_ref"])
            move = {"action": "reply", "args": args}
        else:
            move = {"action": "sleep", "args": {}}
        self.step += 1
        return json.dumps(move, ensure_ascii=False)


async def scenario(kit, root, candidate, old_logic, *, react_first=False, permission=None):
    from a2a.helpers import get_data_parts, new_text_part
    from a2a.server.request_handlers import DefaultRequestHandler

    sys.addaudithook(deny_network)
    root.mkdir()
    (root / "logs/sales_choices").mkdir(parents=True)
    if react_first:
        assert permission is not None and kit.A2A_WAIT == 70
        (root / "sales_routing.json").write_text('{"auto_handler":false}', encoding="utf-8")
    market_control = root / "app/market-control"
    market_control.mkdir(parents=True)
    (market_control / "regular_buyers.json").write_text(json.dumps({BUYER: 1}), encoding="utf-8")
    (market_control / "moving_avg_costs.json").write_text(
        json.dumps({"costs": {SKU: {"B": 3000}}}), encoding="utf-8")
    base_hold = {"held": {"buyer": "someone-else", "task": "fixture", "until": time.time() + 300}}
    book = root / "reserved_units.json"
    book.write_text(json.dumps(base_hold), encoding="utf-8")
    original_book = book.read_bytes()
    policy = root / "policy.json"
    policy.write_text('{"b_margin_pct": 18}', encoding="utf-8")
    logic = (candidate / LOGIC).read_bytes()
    test = (candidate / TEST).read_bytes()
    install_bundle(root, logic, test, version=91 if react_first else 1, permission=permission)
    child_mode = 'quote_gate_child' if react_first else 'quote_fixture_child'
    sign_path = root / ("logs/sales_choices/fake-signatures.jsonl" if react_first else "logs/fake-signatures.jsonl")
    wrapper = root / "fixture_child.py"
    wrapper.write_text(
        f"import sys,runpy\nsys.dont_write_bytecode=True\nsys.path.insert(0,{str(candidate / 'kit')!r})\n"
        f"sys.path.insert(0,{str(STAGE)!r})\n"
        f"runpy.run_path({str(Path(__file__).resolve())!r},run_name={child_mode!r})\n",
        encoding="utf-8",
    )
    signer = Mock(url="https://fixture.invalid/never-called")
    signer.grant.return_value = "synthetic-grant"
    ctx = dict(tokens={"shop": "offline"}, addresses={"shop": "fixture"}, shop_url="https://fixture.invalid",
               name="fixture", market="https://fixture.invalid", signer=signer)
    model = ScriptedModel()
    executor = None
    artifacts = []
    times = {}
    active_turn = None
    calls = {}
    delivered_replies = []

    def capture_handler(**kw):
        nonlocal executor
        executor = kw["agent_executor"]
        return DefaultRequestHandler(**kw)

    class Message:
        def __init__(self, text, buyer):
            from google.protobuf.struct_pb2 import Struct
            self.parts = [new_text_part(text)]
            self.metadata = Struct()
            self.metadata["from"] = buyer

        def HasField(self, name):
            return name == "metadata"

    class Updater:
        def __init__(self, **kwargs):
            pass

        def new_agent_message(self, *, parts):
            return parts

        async def requires_input(self, msg):
            delivered_replies.append(msg[0].text)

        async def add_artifact(self, *, parts, name):
            artifacts.extend(parts)

    with patch.object(kit, "RUNNER", wrapper), patch.object(kit, "log", lambda *_: None), \
            patch("a2a.server.request_handlers.DefaultRequestHandler", capture_handler), \
            patch("a2a.server.tasks.TaskUpdater", Updater), \
            patch.object(kit.sealed_cycle, "record_checkout", wraps=kit.sealed_cycle.record_checkout) as sealed:
        tb = kit.Toolbox(root, ctx, rescan_interval=0)
        assert not tb.warnings and tb.handler("a2a") == "sales_handler"
        mind = kit.Mind(root, {}, model, tb, ctx, ["shop"])
        kit.agent_app(root, "fixture", mind, tb, [])
        pending = asyncio.Queue()
        real_deliver = mind.deliver
        real_call = tb.call

        def deliver(event):
            if react_first and active_turn:
                assert not calls[active_turn], "Tool called before ReAct"
            real_deliver(event)
            pending.put_nowait(event)

        def call(name, args, **kw):
            if active_turn:
                calls[active_turn].append((name, args.get("mode"), kw.get("handler_kind")))
            return real_call(name, args, **kw)

        mind.deliver, tb.call = deliver, call

        async def turn(label, kind, task, text, buyer):
            nonlocal active_turn
            active_turn = label
            calls[label] = []
            model.begin(kind, task)
            context = SimpleNamespace(current_task=SimpleNamespace(id=task, context_id=task), message=Message(text, buyer))
            start = time.perf_counter()
            signatures_before = len(sign_path.read_bytes().splitlines()) if sign_path.exists() else 0
            artifacts_before = len(artifacts)
            work = asyncio.create_task(executor.execute(context, None))
            queued = asyncio.create_task(pending.get())
            done, _ = await asyncio.wait((queued, work), timeout=10, return_when=asyncio.FIRST_COMPLETED)
            if work in done or queued not in done:
                queued.cancel()
                if work in done:
                    work.result()
                else:
                    work.cancel()
                raise AssertionError(f"no pending A2A event: {label}")
            event = queued.result()
            if react_first:
                assert event.text == text
            replies_before = len(delivered_replies)
            if react_first:
                await asyncio.wait_for(asyncio.gather(work, asyncio.to_thread(mind.run_once,[event])),
                                       timeout=max(0, kit.A2A_WAIT-(time.perf_counter()-start)))
            else:
                mind.run_once([event])
                await asyncio.wait_for(work, timeout=10)
            times[label] = round((time.perf_counter() - start) * 1000, 1)
            active_turn = None
            assert len(delivered_replies) == replies_before+1 and delivered_replies[-1] == event.answer["reply"]
            signed_now = len(sign_path.read_bytes().splitlines()) if sign_path.exists() else 0
            assert signed_now - signatures_before == int(kind == "issue")
            sent_data = kit.plain(get_data_parts(artifacts[artifacts_before:]))
            assert sent_data == ([event.answer["data"]] if kind == "issue" else [])
            assert times[label] < kit.A2A_WAIT*1000
            expected = [] if react_first else [("sales_handler", None, "a2a")]
            assert calls[label] == expected + [("sales_handler", "quote" if kind == "quote" else "issue", None)]
            return event

        def no_sale():
            assert book.read_bytes() == original_book
            assert not (root / "logs/checkout_audit.jsonl").exists() and not artifacts
            assert not sign_path.exists()
            assert not (root / "reserved_units.json.tmp").exists()
            assert not (market_control / "sales_inventory_snapshot.json.tmp").exists()

        text = f"{ITEM} {SKU} B등급 가격만요. 결제서 보내지 마세요."
        regular_quote = await turn("regular_quote", "quote", "regular", text, BUYER)
        ordinary_quote = await turn("ordinary_quote", "quote", "ordinary", text, "ordinary-buyer")
        for ev in (regular_quote, ordinary_quote):
            assert ev.done.is_set() and ev.answer["data"] is None
        regular_price = int(QUOTE.fullmatch(regular_quote.answer["reply"])[3])
        ordinary_price = int(QUOTE.fullmatch(ordinary_quote.answer["reply"])[3])
        assert regular_price < ordinary_price
        no_sale()
        assert signer.grant.call_count == 0
        assert not (market_control / "sales_inventory_snapshot.json").exists()
        # Only the pre-existing auto-defer path called the sealed helper; quotes did not.
        assert sealed.call_count == (0 if react_first else 2)

        probe = kit.Event("a2a", "fixture", "네, 그 가격에 구매합니다.", task="probe")
        probe.claim, probe.reply_by = BUYER, time.monotonic() + 60
        real_deliver(probe)
        args = dict(sku=SKU, grade="B", task_id="probe")
        missing = mind._sales_call("sales_handler", dict(args, mode="issue"), [probe])
        assert not missing["ok"] and "No agreed price" in missing["error"] and not signer.grant.called
        if not react_first:  # Paired-release test keeps the exact bundle immutable for all turns.
            install_bundle(root, old_logic, test, version=2)
            for extra in (dict(mode="quote"), dict(mode="issue", price=regular_price)):
                mixed = mind._sales_call("sales_handler", dict(args, **extra), [probe])
                assert not mixed["ok"] and "quote-only protocol" in mixed["error"] and not signer.grant.called
            install_bundle(root, logic, test, version=3)
        wrong = mind._sales_call("sales_handler", dict(args, price=ordinary_price), [probe])
        assert wrong["reconfirm"] and wrong["quote"]["price"] == regular_price
        mind.reply(dict(to=probe.id, text="모의 검증 종료."))
        no_sale()

        policy.write_text('{"b_margin_pct": 23}', encoding="utf-8")
        changed = await turn("changed_acceptance", "changed", "regular", "네, 그 가격에 구매합니다.", BUYER)
        assert changed.answer["data"] is None and "다시 확인" in changed.history[-1]["you"]
        no_sale()
        policy.write_text('{"b_margin_pct": 18}', encoding="utf-8")
        issued = await turn("ordinary_purchase", "issue", "ordinary", "네, 그 가격에 구매합니다.", "ordinary-buyer")
        assert issued.answer["data"]["price"] == ordinary_price and len(artifacts) == 1
        assert issued.answer["data"]["checkout_jwt"] == JWT and JWT not in str(issued.history)

        # Obtain a fresh regular quote in an independent fixture task, with stock reset only in scratch.
        book.write_bytes(original_book)
        await turn("second_regular_quote", "quote", "fresh-regular", text, BUYER)
        issued_reg = await turn("regular_purchase", "issue", "fresh-regular", "네, 그 가격에 구매합니다.", BUYER)
        assert issued_reg.answer["data"]["price"] == regular_price and len(artifacts) == 2
        signatures = [json.loads(line) for line in sign_path.read_text().splitlines()]
        audit = [json.loads(line) for line in (root / "logs/checkout_audit.jsonl").read_text().splitlines()]
        assert [row["price"] for row in signatures] == [ordinary_price, regular_price]
        assert [row["price"] for row in audit] == [ordinary_price, regular_price]
        assert [row["item"] for row in signatures] == [SKU, SKU]
        assert [row["claim"] for row in signatures] == ["B","B"]
        for issued_ev in (issued, issued_reg):
            assert issued_ev.answer["data"]["unit"] == "eligible" and issued_ev.answer["data"]["sku"] == SKU
        assert ordinary_price == 3827 and regular_price == 3712
    result = dict(passed=True, elapsed_ms=times, ordinary_price=ordinary_price, regular_price=regular_price,
                  fake_signatures=len(signatures), purchase_artifacts=len(artifacts), live_calls=0)
    if react_first:
        result.update(route="react_first", auto_sales_calls=sum(kind=="a2a" for row in calls.values() for _,_,kind in row),
                      budget_ms=70000, final_replies=len(delivered_replies), model="scripted")
    print(json.dumps(result))
    return result


def verify():
    old_logic, runner = git_bytes(LOGIC), git_bytes("kit/forge_runner.py")
    with tempfile.TemporaryDirectory(prefix="scratch-", dir=STAGE) as tmp:
        scratch = Path(tmp)
        candidate = scratch / "candidate"
        report = build(candidate)
        (candidate / "kit/forge_runner.py").write_bytes(runner)  # fixture dependency, not a candidate artifact
        sys.path.insert(0, str((candidate / TEST).parent))
        with patch.dict(os.environ, {key: tmp for key in ("TEMP", "TMP", "TMPDIR")}), \
                patch.object(tempfile, "tempdir", tmp):
            runpy.run_path(str(candidate / TEST), run_name="__main__")
            asyncio.run(scenario(load_kit(candidate), scratch / "project", candidate, old_logic))
        print(json.dumps(report, sort_keys=True))


if __name__ == "quote_fixture_child":
    child()
elif __name__ == "quote_gate_child":
    child("logs/sales_choices/fake-signatures.jsonl")
elif __name__ == "__main__":
    verify()
