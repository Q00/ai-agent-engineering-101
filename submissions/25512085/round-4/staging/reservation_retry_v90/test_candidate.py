"""Offline checks only: fake sales inventory/signer and actual SDK task snapshots."""
import asyncio
import base64
from contextlib import chdir
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from build_candidate import candidate, git_bytes, PINS, sha

TOKEN = "eyJfixture.claim.signature"
SKU = "G0746760c"
UNIT = "unit-test-1"
ARGS = {"task_id": "test-task", "_waiting_from": "buyer", "_waiting_text": "둥굴레차 B등급 살게요",
        "claimed_from": "buyer", "sku": SKU, "grade": "B"}
FILES = candidate()
KIT, SALES = PINS
TMP = Path(os.environ["TEMP"]) / "opencode" if os.name == "nt" else None


def load_sales(path):
    ns = {"__file__": str(path)}
    exec(compile(FILES[SALES], str(path), "exec"), ns)
    unit = {"unit": UNIT, "sku": SKU, "grade": "B", "cost": 3000, "kind": "food", "cert": "fixture",
            "hours_left": 2}
    ns.update(_reg_lookup=lambda buyer: 1, _fetch_inventory=lambda kit: [unit], _compute_price=lambda *a: (3248, ""))
    return ns


def process(root):
    os.chdir(root)
    ns = load_sales(Path(root) / SALES)
    def sign(*_):
        with Path("signs").open("ab") as f:
            f.write(b"1")
        time.sleep(0.35)
        return TOKEN
    Path("ready-" + str(os.getpid())).touch()
    while not Path("start").exists():
        time.sleep(0.01)
    ns["run"](ARGS, SimpleNamespace(name="shop", shop_url="fixture", sign_jwt=sign))


def load_kit(root):
    """Only adapters unrelated to app/dispatch are stubbed; no working tree imports."""
    names = ("maroo forge_runner market_kit tool_versions sealed_cycle approved_forge verified_dispatch "
             "direct_forge_runtime direct_forge_policy forge_integrity_watch mind_liveness shop_restock_context "
             "approved_forge_supply_idle").split()
    mods = {n: ModuleType(n) for n in names}
    for n, k, v in (("verified_dispatch", "runner_input", None), ("direct_forge_policy", "routing", None),
                    ("direct_forge_policy", "DirectForgeDenied", ValueError), ("mind_liveness", "MindLiveness", None),
                    ("approved_forge_supply_idle", "SupplyActivity", None),
                    ("approved_forge_supply_idle", "track_supply_calls", lambda fn: fn)):
        setattr(mods[n], k, v)
    ns = {"__name__": "candidate_kit", "__file__": str(root / KIT)}
    with patch.dict(sys.modules, mods), patch.object(sys, "path", sys.path[:]):
        exec(compile(FILES[KIT], str(root / KIT), "exec"), ns)
    ns["talk_seen"] = lambda *a, **kw: None
    return ns


class CandidateTest(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory(prefix="reservation-retry-v90-", dir=TMP)
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.lock = self.root / "reserved_units.json.retry.lock"
        self.lock.touch()
        self.book = self.root / "reserved_units.json"

    def test_exact_until_and_no_inventory_on_live_retry(self):
        ns = load_sales(self.root / SALES)
        signs = []
        kit = SimpleNamespace(name="shop", shop_url="fixture", sign_jwt=lambda *a: signs.append(a) or TOKEN)
        now = [10_000]
        ns["_now"] = lambda: now[0]
        with chdir(self.root):
            first = ns["run"](ARGS, kit)
            raw = self.book.read_bytes()
            self.assertEqual(first["data"]["until"], 10_120)
            def no_inventory(_):
                self.fail("live retry read actual inventory")
            ns["_fetch_inventory"] = no_inventory
            for timestamp, args in (
                (10_001, ARGS), (10_119, ARGS), (10_119, dict(ARGS, grade="C")),
                (10_119, dict(ARGS, quantity=2)),
                (10_119, dict(ARGS, _waiting_from="other", claimed_from="other")),
                (10_120, dict(ARGS, _waiting_text="이전 결제서 다시 보내주세요")),
                (10_125, dict(ARGS, task_id="other", _waiting_text="결제서 재발급과 두유도 사겠습니다")),
            ):
                now[0] = timestamp
                self.assertFalse(ns["run"](args, kit)["ok"])
                self.assertEqual(self.book.read_bytes(), raw)
            self.assertEqual(len(signs), 1)

    def test_failed_write_and_uncertain_signer(self):
        ns = load_sales(self.root / SALES)
        signs = []
        def sign(*_):
            signs.append(1)
            raise TimeoutError()
        kit = SimpleNamespace(name="shop", shop_url="fixture", sign_jwt=sign)
        with chdir(self.root):
            write = ns["_write_json_atomic"]
            with patch.dict(ns, _write_json_atomic=lambda *a: (_ for _ in ()).throw(OSError())):
                self.assertFalse(ns["run"](ARGS, kit)["ok"])
            self.assertEqual(signs, [])
            self.assertIs(ns["_write_json_atomic"], write)
            self.book.write_text("invalid", encoding="utf-8")
            self.assertFalse(ns["run"](ARGS, kit)["ok"])
            self.assertEqual(signs, [])
            self.book.unlink()
            self.assertFalse(ns["run"](ARGS, kit)["ok"])
            raw = self.book.read_bytes()
            self.assertFalse(ns["run"](ARGS, kit)["ok"])
            self.assertEqual(self.book.read_bytes(), raw)
            self.assertEqual(signs, [1])

    def test_concurrent_processes_do_not_overwrite_or_sign_twice(self):
        cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(self.root)]
        workers = [subprocess.Popen(cmd) for _ in range(2)]
        try:
            end = time.monotonic() + 12
            while len(list(self.root.glob("ready-*"))) != 2 and time.monotonic() < end:
                time.sleep(.02)
            self.assertEqual(len(list(self.root.glob("ready-*"))), 2)
            (self.root / "start").touch()
            self.assertEqual([w.wait(12) for w in workers], [0, 0])
            self.assertEqual((self.root / "signs").read_bytes(), b"1")
            self.assertEqual(list(json.loads(self.book.read_bytes())), [UNIT])
            self.assertFalse(self.book.with_suffix(".json.tmp").exists())
        finally:
            for w in workers:
                if w.poll() is None:
                    w.kill()
                    w.wait()

    def test_verified_runner_live_hold_with_no_write_or_wallet_permission(self):
        self.book.write_text(json.dumps({UNIT: dict(buyer="buyer", task="test-task",
                                                   until=int(time.time()) + 120)}), encoding="utf-8")
        raw = self.book.read_bytes()
        runner = self.root / "forge_runner.py"
        runner.write_bytes(git_bytes("kit/forge_runner.py"))
        files = {"logic.py": FILES[SALES], "test.py": FILES["tools/sales_handler/test.py"],
                 "permission.yml": b"name: sales_handler\nversion: 90\npermission:\n  write: []\n  network: []\n"}
        req = dict(root=str(self.root), args=ARGS,
                   verified_files={k: base64.b64encode(v).decode() for k, v in files.items()},
                   verified_sha={k: sha(v) for k, v in files.items()})
        cmd = [sys.executable, "-I", "-B", str(runner), "sales_handler", "call", "--verified"]
        def run():
            result = subprocess.run(cmd, input=json.dumps(req), capture_output=True, text=True,
                                    encoding="utf-8", check=True, timeout=10)
            return json.loads(result.stdout.split("@@forge-result@@ ")[1])
        self.assertEqual(run(), {"ok": True, "result": {"defer": True}})
        req["confirmed_turn"] = dict(task=ARGS["task_id"], buyer="buyer", text=ARGS["_waiting_text"])
        self.assertIn("예약 연장", run()["result"]["error"])
        self.assertEqual(self.book.read_bytes(), raw)

    def test_real_a2a_original_and_no_artifact_echo(self):
        asyncio.run(self.a2a())

    async def a2a(self):
        import httpx
        import threading
        ns = load_kit(self.root)
        until = int(time.time()) + 110
        calls = []
        book = {}
        class Mind:
            pending_lock = threading.Lock()
            a2a_active = 0
            def deliver(_, ev):
                calls.append(ev.text)
                if ev.text == "fixture-buy":
                    h = dict(task=ev.task, buyer=ev.claim, sku=SKU, grade="B", price=3248, until=until)
                    book[UNIT] = h
                    self.book.write_text(json.dumps(book), encoding="utf-8")
                    data = {k: h[k] for k in ("sku", "grade", "price", "until")}
                    ev.answer = dict(reply="original", checkout_ref="ref", data=dict(data, unit=UNIT, checkout_jwt=TOKEN))
                else:
                    ev.answer = dict(reply="no-attachment")
                ev.done.set()
            def finish_customer_wait(_, ev):
                return ev.answer
        toolbox = SimpleNamespace(handler=lambda _: None, ctx={})
        app = ns["agent_app"](self.root, "shop", Mind(), toolbox, [None])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://fixture") as c:
            counter = 0
            async def rpc(method, params):
                nonlocal counter
                counter += 1
                r = await c.post("/", headers={"A2A-Version": "1.0"},
                                 json=dict(jsonrpc="2.0", id=counter, method=method, params=params))
                return r.json()
            async def send(text, buyer="buyer", task=None, ctx=None, data=None):
                msg = dict(messageId=f"message-{counter}", role="ROLE_USER", parts=[dict(text=text)],
                           metadata={"from": buyer})
                if task is not None:
                    msg.update(taskId=task, contextId=ctx)
                if data is not None:
                    msg["parts"].append(dict(data=data))
                return await rpc("SendMessage", {"message": msg})
            first = (await send("fixture-buy"))["result"]["task"]
            task, ctx = first["id"], first["contextId"]
            self.assertIn(TOKEN, json.dumps(first))
            raw = self.book.read_bytes()
            pure = await send("기존 결제서 다시 보내주세요", task=task, ctx=ctx)
            self.assertIn("앞서 받은", json.dumps(pure, ensure_ascii=False))
            same = await send(f"둥굴레차 B등급 1개 unit={UNIT} 결제서 다시 보내주세요", task=task, ctx=ctx)
            self.assertIn("앞서 받은", json.dumps(same, ensure_ascii=False))
            self.assertNotIn(TOKEN, json.dumps(same))
            for r in (pure, await rpc("GetTask", {"id": task}),
                      await send("결제서 다시 보내주세요", buyer="other", task=task, ctx=ctx),
                      await send("결제서 다시 보내주세요", task=task, ctx="wrong"),
                      await send("결제서 다시 보내주세요"),
                      await send("둥굴레차 C등급 결제서 다시 보내주세요", task=task, ctx=ctx),
                      await send("둥굴레차 B등급 unit=other 결제서 다시 보내주세요", task=task, ctx=ctx),
                      await send("둥굴레차 B등급 2개 결제서 다시 보내주세요", task=task, ctx=ctx),
                      await send("결제서 다시 보내주세요 그리고 두유 주세요", task=task, ctx=ctx),
                      await send("결제서 다시 보내주세요", task=task, ctx=ctx, data={"quantity": 2})):
                self.assertNotIn(TOKEN, json.dumps(r))
                if r is not pure:
                    # Only inspect the newest status, not the task's historical replies.
                    reply = r.get("result", {}).get("task", {}).get("status", {})
                    self.assertNotIn("앞서 받은", json.dumps(reply, ensure_ascii=False))
            self.assertEqual(self.book.read_bytes(), raw)
            self.assertEqual(calls, ["fixture-buy"])
            book[UNIT]["until"] = int(time.time())
            self.book.write_text(json.dumps(book), encoding="utf-8")
            expired = await send("결제서 다시 보내주세요", task=task, ctx=ctx)
            latest = expired["result"]["task"]["status"]
            self.assertIn("확인하지 못했습니다", json.dumps(latest, ensure_ascii=False))
            self.assertNotIn(TOKEN, json.dumps(expired))
            self.assertEqual(calls, ["fixture-buy"])
            lost = (await send("fixture-no-attachment"))["result"]["task"]
            book[UNIT].update(task=lost["id"], until=until)
            self.book.write_text(json.dumps(book), encoding="utf-8")
            absent = await send("결제서 다시 보내주세요", task=lost["id"], ctx=lost["contextId"])
            reply = json.dumps(absent["result"]["task"]["status"], ensure_ascii=False)
            self.assertIn("확인하지 못했습니다", reply)
            self.assertIn("최초 만료", reply)
            self.assertNotIn("앞서 받은", reply)
            self.assertNotIn(TOKEN, json.dumps(absent))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        process(sys.argv[2])
    else:
        unittest.main()
