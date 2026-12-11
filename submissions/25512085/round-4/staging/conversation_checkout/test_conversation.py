"""Offline A2A executor + ReAct + verified subprocess; only loopback fake signing."""
import asyncio
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

import build


SKU = "G1234abcd"
JWT = "eyJfixture.fixture.fake"
RUNNER_SHA = "47b1ef002da564b60596a8913f8efd733ce696dd04e2743776be52e28df59064"
PERMISSION = b"""name: sales_handler
version: 1
description: Offline sales fixture
permission:
  identity: [shop]
  wallet: [sign_jwt]
  network: [fixture.invalid]
  handles: [a2a]
  write: [reserved_units.json, reserved_units.json.tmp, logs, app/market-control]
"""


CHILD = """
import io, json, sys, urllib.request
sys.dont_write_bytecode = True
import forge_runner

real_urlopen = urllib.request.urlopen

def fixture_urlopen(req, *args, **kwargs):
    if req.full_url == "https://fixture.invalid/api/inventory":
        unit = dict(sku="G1234abcd", grade="B", name="Fixture", kind="food",
                    list_price=5000, cost=2700, hours_left=72, cert="fixture", unit="unit")
        return io.BytesIO(json.dumps({"units": [unit]}).encode())
    if req.full_url.startswith("http://127.0.0.1:"):
        return real_urlopen(req, *args, **kwargs)
    raise AssertionError("unexpected outbound request")

urllib.request.urlopen = fixture_urlopen
forge_runner.main()
"""


class Updater:
    def __init__(self, event_queue, **kwargs):
        self.out = event_queue

    def new_agent_message(self, *, parts):
        return parts

    async def requires_input(self, msg):
        if self.out.get("delivery_failure") == "status" and self.out["artifacts"]:
            self.out["delivery_failure"] = None
            raise OSError("fixture lost status update after artifact enqueue")
        self.out["text"] = msg[0].text

    async def add_artifact(self, *, parts, name):
        self.out["artifact_calls"] += 1
        self.out["artifacts"].extend(parts)
        if self.out.get("delivery_failure") == "artifact":
            raise OSError("fixture lost artifact enqueue response")


class Model:
    def __init__(self):
        self.calls = 0
        self.actions = []

    def complete(self, messages):
        self.calls += 1
        if not self.actions:
            return json.dumps({"action": "sleep", "args": {"seconds": 1}})
        return json.dumps(self.actions.pop(0))


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from a2a.server.request_handlers import DefaultRequestHandler

        stack = ExitStack()
        self.addCleanup(stack.close)
        scratch = os.environ.get("LOCALAPPDATA")
        preferred = Path(scratch) / "Temp/opencode" if scratch else None
        root = Path(stack.enter_context(tempfile.TemporaryDirectory(
            prefix="conversation-checkout-", dir=preferred if preferred and preferred.is_dir() else None)))
        candidate = root / "candidate"
        build.build(candidate)
        self.root = root / "shop"
        target = self.root / "tools/sales_handler"
        target.mkdir(parents=True)
        (self.root / "logs").mkdir()
        (self.root / "app/market-control").mkdir(parents=True)
        for name in ("logic.py", "test.py"):
            (target / name).write_bytes((candidate / "tools/sales_handler" / name).read_bytes())
        (target / "permission.yml").write_bytes(PERMISSION)
        (target / "forge.json").write_text(json.dumps({
            "tool": "sales_handler", "version": 1, "sha256": {
                name: build.digest((target / name).read_bytes())
                for name in ("logic.py", "test.py", "permission.yml")
            }}), encoding="utf-8")
        kit_path = build.STAGE.parents[1] / "kit"
        runner_path = candidate / "kit/forge_runner.py"
        runner_raw = subprocess.check_output(
            ["git", "cat-file", "blob",
             "df87e54500b6ec4529d67171e263562eeb8f42f1:submissions/25512085/round-4/kit/forge_runner.py"],
            cwd=build.REPO)
        self.assertEqual(build.digest(runner_raw), RUNNER_SHA)
        runner_path.write_bytes(runner_raw)
        child = candidate / "kit/child.py"
        child.write_text(f"import sys\nsys.path.insert(0, {str(child.parent)!r})\n" + CHILD, encoding="utf-8")
        market = ModuleType("market_kit")
        market.write_json = lambda path, doc: path.write_text(json.dumps(doc), encoding="utf-8")
        self.signatures = []
        self.fail_signing = False
        self.signing_started = threading.Event()
        self.wallet_release = threading.Event()
        stack.callback(self.wallet_release.set)
        self.delay_signing = False

        def fake_sign(key, payload):
            self.signatures.append(payload)
            self.signing_started.set()
            if self.delay_signing:
                self.wallet_release.wait(10)
            if self.fail_signing:
                raise OSError("fixture lost signer response")
            return JWT

        market.jwt_sign = fake_sign
        stack.enter_context(patch.dict(sys.modules, {"maroo": ModuleType("maroo"), "market_kit": market}))
        stack.enter_context(patch.object(sys, "path", [str(candidate / "kit"), str(kit_path), *sys.path]))
        spec = importlib.util.spec_from_file_location("fixture_kit", candidate / build.KIT)
        self.kit = kit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kit)
        stack.enter_context(patch.object(kit, "RUNNER", child))
        stack.enter_context(patch.object(kit, "log", lambda *args: None))
        self.signer = signer = kit.Signer({"shop": object()}, self.root)
        report_server_error = signer.http.handle_error

        def ignore_expected_disconnect(*args):
            if not self.delay_signing or not isinstance(sys.exc_info()[1], ConnectionError):
                report_server_error(*args)

        stack.enter_context(patch.object(signer.http, "handle_error", ignore_expected_disconnect))
        stack.callback(signer.http.server_close)
        stack.callback(signer.http.shutdown)
        ctx = dict(tokens={"shop": "offline"}, addresses={"shop": "offline"}, signer=signer,
                   shop_url="https://fixture.invalid", market="https://fixture.invalid", name="fixture")
        self.toolbox = kit.Toolbox(self.root, ctx, rescan_interval=0)
        self.model = Model()
        self.mind = kit.Mind(self.root, {}, self.model, self.toolbox, ctx, ["shop"])

        def capture(**kwargs):
            self.executor = kwargs["agent_executor"]
            return DefaultRequestHandler(**kwargs)

        with (patch("a2a.server.request_handlers.DefaultRequestHandler", capture),
              patch("a2a.server.tasks.TaskUpdater", Updater)):
            kit.agent_app(self.root, "fixture", self.mind, self.toolbox, [])

    async def turn(self, text, *, task="task", ctx="context", buyer="buyer",
                   message_id=None, parts=None, think=False, forge_issue=False, context_in_message=True,
                   message_task=None, message_context=None, delivery_failure=None):
        from a2a.helpers import new_message, new_text_part

        message = new_message(parts=parts or [new_text_part(text)], task_id=message_task or task,
                              context_id=(message_context or ctx) if context_in_message else None)
        message.metadata["from"] = buyer
        if message_id:
            message.message_id = message_id
        out = {"artifacts": [], "artifact_calls": 0, "delivery_failure": delivery_failure}
        request = SimpleNamespace(message=message, current_task=SimpleNamespace(id=task, context_id=ctx))
        serving = asyncio.create_task(self.executor.execute(request, out))
        if think:
            for _ in range(200):
                if self.mind.waiting_customers():
                    break
                await asyncio.sleep(0.005)
            ev, = self.mind.waiting_customers()
            args = dict(mode="quote", sku=SKU, grade="B", quantity=1, to=ev.id, task_id=task)
            if forge_issue:
                self.model.actions.append({"action": "sales_handler", "args": dict(
                    args, mode="issue", price=1234, _checkout_auth="0"*64)})
            self.model.actions.append({"action": "sales_handler", "args": args})
            await asyncio.to_thread(self.mind.run_once, [ev])
        await asyncio.wait_for(serving, timeout=10)
        return out

    async def quote(self, **kwargs):
        out = await self.turn(f"{SKU} B등급 가격 알려주세요.", think=True, **kwargs)
        self.assertFalse(out["artifacts"])
        marker = out["text"].splitlines()[-1]
        self.assertRegex(marker, r"^구매확정 [0-9a-f]{16}$")
        return marker, int(re.search(r"/ (\d+)원", out["text"])[1])

    async def test_exact_reply_auto_attaches_once_without_a_model_call(self):
        marker, price = await self.quote(forge_issue=True, message_id="quote-1")
        self.assertEqual(self.signatures, [])
        self.assertFalse((self.root / "reserved_units.json").exists())
        calls = self.model.calls
        self.assertFalse((await self.turn(marker, task="other"))["artifacts"])
        self.assertFalse((await self.turn(marker, ctx="other"))["artifacts"])
        self.assertFalse((await self.turn(marker, buyer="other"))["artifacts"])
        self.assertFalse((await self.turn(marker, message_id="quote-1"))["artifacts"])
        results = await asyncio.gather(self.turn(marker, message_id="accept"),
                                       self.turn(marker, message_id="accept-second"))
        self.assertEqual(sorted(len(r["artifacts"]) for r in results), [0, 1], results)
        self.assertEqual(self.model.calls, calls)
        self.assertEqual(len(self.signatures), 1)
        self.assertEqual(self.signatures[0]["price"], price)
        self.assertIn(JWT, str(next(r["artifacts"] for r in results if r["artifacts"])))
        replay = await self.turn(marker, message_id="accept")
        self.assertFalse(replay["artifacts"])
        self.assertIn("이미 처리한 구매 확정", replay["text"])
        self.assertEqual(len(self.signatures), 1)

    async def test_mixed_wrong_and_replaced_confirmation_never_sign(self):
        from a2a.helpers import new_data_part, new_text_part

        marker, _ = await self.quote()
        out = await self.turn(marker, parts=[new_text_part(marker), new_data_part({"confirm": marker})])
        self.assertFalse(out["artifacts"])
        newer, _ = await self.quote()
        self.assertNotEqual(marker, newer)
        self.assertFalse((await self.turn(marker))["artifacts"])
        newest, _ = await self.quote()
        self.assertFalse((await self.turn(newest + " 맞으면 살게요"))["artifacts"])
        self.assertEqual(self.signatures, [])

    async def test_task_id_only_sdk_followup_keeps_offer_after_conflicting_envelopes(self):
        marker, _ = await self.quote()
        for override in ({"message_context": "different"}, {"message_task": "different"}, {"buyer": "other"}):
            with self.subTest(override=override):
                out = await self.turn(marker, **override)
                self.assertFalse(out["artifacts"])
        self.assertEqual(self.signatures, [])
        good = await self.turn(marker, context_in_message=False)
        self.assertEqual(len(good["artifacts"]), 1)
        self.assertEqual(len(self.signatures), 1)

    async def test_talk_log_and_market_export_never_receive_confirmation_text(self):
        sent = []
        recorded = threading.Event()

        def fake_talk(request, *, timeout):
            self.assertEqual(request.full_url, "https://fixture.invalid/api/talk")
            sent.append(json.loads(request.data))
            if len(sent) == 3:
                recorded.set()
            return SimpleNamespace(read=lambda: b"")

        with (patch.dict(self.toolbox.ctx["tokens"], {"shop": "fixture-export-token"}),
              patch.object(self.kit.urllib.request, "urlopen", fake_talk)):
            marker, _ = await self.quote()
            bare = marker.split()[1]
            raw = f"사적인 구매 메모입니다: {bare}"
            await self.turn(raw, task="other")
            self.assertTrue((await self.turn(marker))["artifacts"])
            self.assertTrue(await asyncio.to_thread(recorded.wait, 5))
        path = self.root / "logs/talk.jsonl"
        logged = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for records in (sent, logged):
            self.assertEqual(len(records), 3)
            serialized = json.dumps(records, ensure_ascii=False)
            self.assertNotIn(bare, serialized)
            self.assertNotIn(raw, serialized)
            self.assertNotIn(marker, serialized)
            self.assertIn(f"{SKU} B등급 가격 알려주세요.", serialized)
            self.assertIn("결제서를 첨부했습니다", serialized)
        self.assertEqual(logged[-1]["checkout"]["checkout_ref"], self.signatures[0]["id"])

    async def test_price_change_does_not_sign_or_reissue_on_replay(self):
        marker, _ = await self.quote()
        (self.root / "policy.json").write_text('{"b_margin_pct": 50}', encoding="utf-8")
        out = await self.turn(marker)
        self.assertFalse(out["artifacts"])
        self.assertIn("새 견적", out["text"])
        self.assertNotIn("결과를 확인할 수 없습니다", out["text"])
        replay = await self.turn(marker)
        self.assertFalse(replay["artifacts"])
        self.assertIn("새 견적", replay["text"])
        self.assertEqual(self.signatures, [])
        self.assertFalse((self.root / "reserved_units.json").exists())

    async def test_ambiguous_signer_failure_never_retries_or_attaches(self):
        marker, _ = await self.quote()
        self.fail_signing = True
        out = await self.turn(marker)
        self.assertFalse(out["artifacts"])
        self.assertIn("발급 또는 전달 결과를 확인할 수 없습니다", out["text"])
        self.assertNotIn("발급하지 않았습니다", out["text"])
        self.assertEqual(len(self.signatures), 1)
        replay = await self.turn(marker)
        self.assertFalse(replay["artifacts"])
        self.assertIn("발급 또는 전달 결과를 확인할 수 없습니다", replay["text"])
        self.assertEqual(len(self.signatures), 1)
        book = json.loads((self.root / "reserved_units.json").read_text(encoding="utf-8"))
        self.assertEqual(book["unit"]["task"], "task")

    async def test_delivery_failure_records_uncertainty_and_never_resends_artifact(self):
        # A different fixture task/grade would still share the single unit, so
        # exercise each failure as a separate run with a new isolated reservation book.
        for failure in ("artifact", "status"):
            with self.subTest(failure=failure):
                self.assertFalse(self.signer.caps)
                task = f"task-{failure}"
                book = self.root / "reserved_units.json"
                book.unlink(missing_ok=True)
                marker, _ = await self.quote(task=task)
                before = len(self.signatures)
                out = await self.turn(marker, task=task, delivery_failure=failure)
                self.assertEqual(out["artifact_calls"], 1)
                self.assertIn("발급 또는 전달 결과를 확인할 수 없습니다", out["text"])
                replay = await self.turn(marker, task=task)
                self.assertEqual(replay["artifact_calls"], 0)
                self.assertIn("발급 또는 전달 결과를 확인할 수 없습니다", replay["text"])
                self.assertEqual(len(self.signatures), before + 1)
                rows = [json.loads(line) for line in
                        (self.root / "logs/talk.jsonl").read_text(encoding="utf-8").splitlines()]
                outcomes = [r["checkout"] for r in rows if r["task_id"] == task and r["checkout"]]
                self.assertEqual(outcomes, [{"outcome": "unconfirmed"}])

    async def test_slow_signer_does_not_block_turn_completion_or_trigger_retry(self):
        marker, _ = await self.quote()
        self.delay_signing = True
        try:
            with patch.object(self.kit, "A2A_WAIT", 4.5):
                out = await self.turn(marker)
            self.assertTrue(self.signing_started.is_set())
            self.assertFalse(self.wallet_release.is_set())
            self.assertFalse(out["artifacts"])
            self.assertIn("발급 또는 전달 결과를 확인할 수 없습니다", out["text"])
            self.assertFalse((await self.turn(marker))["artifacts"])
            self.assertEqual(len(self.signatures), 1)
        finally:
            self.wallet_release.set()

    async def test_expiry_cancel_and_deadline_do_not_create_a_signing_lease(self):
        turns = self.kit.CheckoutTurns()
        key = ("task", "context")
        clock = 100.0
        with patch.object(self.kit.time, "monotonic", side_effect=lambda: clock):
            lease, _ = turns.begin(key, "buyer", "quote", "price", True, 180)
            marker = "구매확정 0123456789abcdef"
            quote = dict(confirm=marker)
            turns.publish(lease, quote)
            turns.finish(lease)
            clock = 161
            lease, accepted = turns.begin(key, "buyer", "late", marker, True, 180)
            self.assertIsNone(accepted)
            turns.publish(lease, quote)
            turns.finish(lease)
            lease, accepted = turns.begin(key, "buyer", "deadline", marker, True, 162)
            self.assertIsNone(accepted)
            turns.publish(lease, quote)
            turns.finish(lease)
            lease, accepted = turns.begin(key, "buyer", "accept", marker, True, 180)
            self.assertIsNotNone(accepted)
            turns.cancel(key)
            with self.assertRaises(PermissionError):
                turns.sign(lease, self.root, {}, lambda: self.fail("late signature"))


if __name__ == "__main__":
    unittest.main()
