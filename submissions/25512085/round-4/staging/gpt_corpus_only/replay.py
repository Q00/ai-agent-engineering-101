"""Aquarium-side executor. Corpus/observations never enter the model transport."""

import asyncio
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from boundary import (BoundaryError, MAX_PROMPT, Wire, case_projection, decode,
                      encode, inventory_rows, move_for_model, require)

HOME = Path(r"C:\ProgramData\AquariumMarketApproval")
PROJECT = HOME / "project"
QA = PROJECT / "qa/sales_handler"
RULES = PROJECT / "rules/sales_rules.json"
REVIEW = HOME / "qa-egress/gpt_corpus_only.sha256"
RUNTIME = HOME / "client-app/round4"
RUNNER_SHA = "47b1ef002da564b60596a8913f8efd733ce696dd04e2743776be52e28df59064"
KIT = "kit/agent_kit.py"
LOGIC = "tools/sales_handler/logic.py"
TEST = "tools/sales_handler/test.py"
MARK = "@@forge-result@@ "
MARKET = "https://fixture.invalid"
SIGNER = MARKET + "/sign"
CAP_FILES = {"policy.json", "reserved_units.json", "app/market-control/regular_buyers.json",
             "app/market-control/moving_avg_costs.json"}
PERMISSION = b"""name: sales_handler
description: Quote one current eligible SKU and grade; args mode=quote, task_id, sku, grade, quantity=1
version: 91
permission:
  identity: [shop]
  wallet: [sign_jwt]
  handles: [a2a]
  write: [reserved_units.json, reserved_units.json.tmp, logs, app/market-control]
"""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(path, obj):
    path.write_bytes(encode(obj))


def sockets_off(event, _args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise BoundaryError("offline_network")


def child(runtime):
    """Real verified forge runner. Intercept only fixture clock, stock, price and signer I/O."""
    import urllib.request

    raw_in, raw_out = sys.stdin.buffer, sys.stdout.buffer
    def receive():
        from boundary import MAX_FRAME
        raw = raw_in.readline(MAX_FRAME + 2)
        require(len(raw) <= MAX_FRAME and raw.endswith(b"\n"), "child_frame")
        return decode(raw)

    def send(value):
        raw_out.write(encode(value) + b"\n")
        raw_out.flush()

    sys.addaudithook(sockets_off)
    bundle = receive()
    req, stock, now, prices = (bundle[k] for k in ("req", "stock", "now", "prices"))
    require(sha(runtime.read_bytes()) == RUNNER_SHA, "runner_pin")
    spec = importlib.util.spec_from_file_location("corp_verified_runner", runtime)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)

    def urlopen(request, *, timeout):
        if (request.full_url == MARKET + "/api/inventory" and request.get_method() == "GET"
                and request.get_header("Authorization") == "Bearer offline" and timeout == 8):
            return io.BytesIO(encode({"units": stock}))
        if request.full_url == SIGNER and request.get_method() == "POST" and timeout == 150:
            send({"sign": decode(request.data)})
            return io.BytesIO(encode(receive()))
        raise BoundaryError("offline_request")

    def exec_logic(code, scope):
        exec(code, scope)
        if scope.get("__name__") == "logic" and sys.argv[1] == "sales_handler":
            require(callable(scope.get("_now")), "clock_hook")
            scope["_now"] = lambda: now
            if prices is not None:
                require(callable(scope.get("_compute_price")), "pricing_hook")
                scope["_compute_price"] = lambda u, *_: tuple(prices[u["unit"]])

    class ForgeOutput(io.StringIO):
        def write(self, text):
            for line in text.splitlines():
                if line.startswith(MARK):
                    send({"forge": json.loads(line[len(MARK):])})
            return len(text)

    # The runner keeps its capability checks and in-memory bundle verification.
    # Its result stays in this local child pipe; stray prints go nowhere.
    with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
        with patch.object(urllib.request, "urlopen", urlopen), patch.object(runner, "exec", exec_logic, create=True), \
                patch.object(sys, "__stdout__", ForgeOutput()), patch.object(sys, "stdin", io.StringIO(encode(req).decode())):
            runner.main()


class StopTurn(Exception):
    pass


class Brain:
    def __init__(self, submit, projection, kit):
        self.submit, self.projection, self.kit = submit, projection, kit
        self.event = self.echo = None
        self.calls = self.decisions = 0
        self.error = None
        self.observations = []

    def complete(self, messages):
        event = self.event
        if event is None or event.done.is_set():
            raise StopTurn()
        try:
            require(len(messages) >= 2 and messages[0]["role"] == "system"
                    and messages[0]["content"].startswith(self.kit.WORLD + "\n\n" + self.kit.FORMAT),
                    "system_prompt")
            # The kit supplies only its versioned system instructions (the
            # dynamic policy injection is disabled in this fixture). None of
            # its raw event, history, response, errors or traces is forwarded.
            context = dict(self.projection, id=event.id)
            approved = [{"role": "system", "content": messages[0]["content"]},
                        {"role": "user", "content": encode({"waiting": context}).decode()}]
            for decision, observed in self.observations:
                approved.extend([{"role": "assistant", "content": encode(decision).decode()},
                                 {"role": "user", "content": "Observation: " + encode(observed).decode()}])
            remaining = event.reply_by - time.monotonic() - 2
            require(remaining > 0 and self.calls < 5 and len(encode(approved)) <= MAX_PROMPT, "model_budget")
            self.calls += 1
            raw = self.submit(approved, remaining)
            # The SDK task and the model-facing task share the case-local alias.
            decision, self.echo = move_for_model(raw, event.id)
            self.decisions += 1
            return decision
        except BoundaryError as exc:
            self.error = exc.args[0]
            raise StopTurn() from None
        except (ValueError, TypeError, KeyError, OSError):
            self.error = "invalid_model_response"
            raise StopTurn() from None

    def observe(self, action, result):
        if not self.echo or action != self.echo["action"]:
            return
        if action == "shop_inventory":
            observation = result  # Already exactly the type/field projection in inventory_rows.
        else:
            observation = {"ok": isinstance(result, dict) and result.get("ok") is True}
        self.observations.append((self.echo, observation))
        self.echo = None


class Clock:
    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def __getattr__(self, attr):
        return getattr(time, attr)


def load_kit(candidate, runtime):
    sys.path.insert(0, str(runtime))
    require(sha((runtime / "forge_runner.py").read_bytes()) == RUNNER_SHA, "runner_pin")
    market = ModuleType("market_kit")
    market.write_json = dump
    # No private key loaders, market clients or Maroo functions exist.
    with patch.dict(sys.modules, {"market_kit": market, "maroo": ModuleType("maroo")}):
        spec = importlib.util.spec_from_file_location("corp_agent_kit", candidate / KIT)
        kit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kit)
    return kit


def install_bundle(root, logic, test):
    target = root / "tools/sales_handler"
    target.mkdir(parents=True, exist_ok=False)
    files = {"logic.py": logic, "test.py": test, "permission.yml": PERMISSION}
    for file, raw in files.items():
        (target / file).write_bytes(raw)
    dump(target / "forge.json", dict(tool="sales_handler", version=91,
                                    sha256={k: sha(v) for k, v in files.items()}))


def model_projection(unit_input):
    """Locally reviewable data only. Never print or serialize as a review log."""
    projection, aliases = case_projection(unit_input.args)
    raw = unit_input.files.get("reserved_units.json")
    holds = json.loads(raw.lstrip("\ufeff")) if raw is not None else {}
    rows = inventory_rows(unit_input.stock, holds, unit_input.now, aliases)
    return projection, rows


def review_digest(projection, rows):
    return sha(encode([projection, rows]))


async def turn(kit, unit_input, root, wrapper, driver, contract, *, reviewed=None, confirm_fixture=False):
    """Execute one pinned message. confirm_fixture is for a separate synthetic test only."""
    from a2a.helpers import get_data_parts, get_message_text, new_message, new_text_part
    from a2a.server.events import EventQueue
    from a2a.server.request_handlers import DefaultRequestHandler
    from a2a.types import Task, TaskArtifactUpdateEvent, TaskStatusUpdateEvent

    args, stock, now, prices = unit_input.args, unit_input.stock, unit_input.now, unit_input.prices
    require(type(now) in (int, float) and math.isfinite(now) and now > 0, "fixture_clock")
    projection, rows = model_projection(unit_input)
    if reviewed is not None:
        require(review_digest(projection, rows) in reviewed, "egress_unreviewed")
    if prices is not None:
        require(type(prices) is dict and all(
            type(v) in (list, tuple) and len(v) == 2 and type(v[0]) is int and v[0] > 0
            and type(v[1]) is str for v in prices.values()), "fixture_prices")
    (root / "logs").mkdir()
    (root / "app/market-control").mkdir(parents=True)
    for name in CAP_FILES & unit_input.files.keys():
        raw = unit_input.files[name]
        data = json.loads(raw.lstrip("\ufeff"))
        buyer = args.get("claimed_from")
        if name.endswith("/regular_buyers.json") and buyer is not None:
            require(type(data) is dict, "fixture_buyer")
            score = data.get(buyer, 0)
            data = {"buyer-qa": score}
        elif name == "reserved_units.json":
            require(type(data) is dict, "fixture_hold")
            for hold in data.values():
                require(type(hold) is dict, "fixture_hold")
                hold["buyer"] = "buyer-qa" if buyer is not None and hold.get("buyer") == buyer else "other-buyer"
                hold["task"] = "task-qa" if hold.get("task") == args["task_id"] else "other-task"
        dump(root / name, data)
    dump(root / "sales_routing.json", {"auto_handler": False})
    # Verified inventory tool exists in the toolbox; its market-facing fixture
    # backend only returns scoped facts rather than raw unit/checkout records.
    inv = root / "tools/shop_inventory"
    inv.mkdir()
    inv_files = {"permission.yml": b"name: shop_inventory\nversion: 1\ndescription: Find current SKU and grade by query; args query, sku, grade (all optional)\npermission:\n  write: []\n",
                 "logic.py": b"def run(args, kit): return {}\n", "test.py": b"def test(*a): pass\n"}
    for name, raw in inv_files.items():
        (inv / name).write_bytes(raw)
    dump(inv / "forge.json", dict(tool="shop_inventory", version=1, sha256={k: sha(v) for k, v in inv_files.items()}))
    brain = Brain(driver, dict(projection, shop="온종일마트", tools={
        "shop_inventory": "Current sale-eligible fixture stock. Optional query, sku and grade.",
        "sales_handler": "Quote only; use mode, task_id, sku, grade and quantity=1.",
        "reply": "Use to (waiting id), text, optional state. Never attach data.",
    }), kit)
    signer = kit.Signer.__new__(kit.Signer)
    signer.keys, signer.root, signer.caps, signer.url = {"shop": object()}, root, {}, SIGNER
    signatures = []
    fake_key = signer.keys["shop"]

    def jwt_sign(key, payload):
        require(key is fake_key, "fixture_signer")
        # Unique deterministic proof of a call, not a valid market credential.
        token = "eyJmaXh0dXJl.bW9jaw." + sha(encode([len(signatures), payload]))[:32]
        signatures.append(contract.Signature(dict(payload), "shop", token))
        return token

    def run_forge(cmd, *, input, timeout, cwd, env, **_):
        require(cmd == [sys.executable, "-I", "-X", "utf8", str(wrapper), "sales_handler", "call", "--verified"]
                and cwd == root, "offline_process")
        end = time.monotonic() + timeout
        with subprocess.Popen(cmd, executable=sys.executable, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              cwd=root, env=env) as proc:
            try:
                wire = Wire(proc.stdout, proc.stdin)
                wire.send(dict(req=decode(input.encode()), stock=stock, now=now, prices=prices))
                while True:
                    msg = wire.receive(end - time.monotonic())
                    if set(msg) == {"sign"}:
                        try:
                            wire.send({"result": signer.do(msg["sign"])})
                        except (BoundaryError, PermissionError, ValueError, KeyError):
                            wire.send({"error": "fixture_signing_rejected"})
                    else:
                        require(set(msg) == {"forge"} and type(msg["forge"]) is dict, "runner_protocol")
                        code = proc.wait(timeout=max(0.01, end - time.monotonic()))
                        require(code == 0, "verified_child_exit")
                        return SimpleNamespace(stdout=MARK + encode(msg["forge"]).decode() + "\n",
                                               stderr="", returncode=code)
            finally:
                if proc.poll() is None:
                    proc.kill()

    ctx = dict(signer=signer, tokens={"shop": "offline"}, addresses={"shop": "fixture"},
               shop_url=MARKET, name="온종일마트", market=MARKET)
    captured = []
    pending = asyncio.Queue()
    autotools = []
    tool_error = []

    class Delivered(EventQueue):
        def __init__(self):
            self.events = []

        async def enqueue_event(self, event):
            self.events.append(event)

    def capture(**kw):
        captured.append(kw["agent_executor"])
        return DefaultRequestHandler(**kw)

    def noop(*a, **k):
        pass

    with (patch("a2a.server.request_handlers.DefaultRequestHandler", capture),
          patch.object(kit, "RUNNER", wrapper), patch.object(kit, "time", Clock(now)),
          patch.object(kit, "subprocess", SimpleNamespace(run=run_forge, TimeoutExpired=subprocess.TimeoutExpired)),
          patch.object(kit, "log", noop), patch.object(kit, "talk_seen", noop),
          patch.object(kit.mk, "jwt_sign", jwt_sign, create=True),
          patch.object(kit.shop_restock_context, "inject", lambda system, _: system),
          patch.object(kit.shop_restock_context, "sample", lambda _: None)):
        toolbox = kit.Toolbox(root, ctx, rescan_interval=0)
        require(not toolbox.warnings and kit.A2A_WAIT == 70, "fixture_toolbox")
        mind = kit.Mind(root, {"max_steps": 6, "run_minutes": 2}, brain, toolbox, ctx, ["shop"])
        # Only the reconstructed projection in Brain.complete may cross the pipe.
        # Raw observations are not written to kit logs.
        mind.step_log = noop
        original_dispatch, toolbox_call, mind_deliver = mind._sales_call, toolbox.call, mind.deliver

        def call(name, args, **kw):
            if name == "sales_handler":
                if kw.get("handler_kind") is not None:
                    autotools.append(1)
                try:
                    out = toolbox_call(name, args, **kw)
                    if (not out.get("ok") or not isinstance(out.get("result"), dict)):
                        tool_error.append(1)
                    return out
                except (BoundaryError, OSError, subprocess.SubprocessError):
                    tool_error.append(1)
                    return {"ok": False, "error": "fixture_tool_failure"}
            return {"ok": False}

        def dispatch(name, args, waiting):
            if name == "shop_inventory":
                q = args.get("query", "").casefold().split()
                selected = [r for r in rows if (not q or all(
                    t in (r["name"] + " " + r["sku"]).casefold() for t in q))
                    and args.get("sku", r["sku"]).casefold() == r["sku"].casefold()
                    and args.get("grade", r["grade"]) == r["grade"]]
                # No query or other strings produced by the model are reflected.
                result = {"ok": True, "items": selected[:40]}
            else:
                result = original_dispatch(name, args, waiting)
            brain.observe(name, result)
            return result

        def deliver(event):
            mind_deliver(event)
            pending.put_nowait(event)

        mind._sales_call, toolbox.call, mind.deliver = dispatch, call, deliver
        kit.agent_app(root, "fixture", mind, toolbox, [])
        task = Task(id="task-qa", context_id="context-qa")

        async def ingress(text):
            message = new_message([new_text_part(text)], task_id=task.id, context_id=task.context_id)
            if projection["buyer"] is not None:
                message.metadata["from"] = projection["buyer"]
            delivered = Delivered()
            started = time.perf_counter()
            work = asyncio.create_task(captured[0].execute(SimpleNamespace(current_task=task, message=message), delivered))
            wait = asyncio.create_task(pending.get())
            try:
                done, _ = await asyncio.wait((work, wait), timeout=70, return_when=asyncio.FIRST_COMPLETED)
                require(bool(done), "ingress_timeout")
                if wait in done:
                    brain.event = wait.result()
                    require(brain.event.text == text and brain.event.task == task.id, "ingress_mismatch")
                    try:
                        await asyncio.to_thread(mind.run_once, [brain.event])
                    except StopTurn:
                        pass
                    if not brain.event.done.is_set():
                        mind.finish_customer_wait(brain.event)
                await asyncio.wait_for(work, timeout=max(0.01, 70 - (time.perf_counter() - started)))
                elapsed = time.perf_counter() - started
            finally:
                for entry in (wait, work):
                    if not entry.done():
                        entry.cancel()
                await asyncio.gather(wait, work, return_exceptions=True)
            replies, attachments = [], []
            for event in delivered.events:
                require(event.task_id == task.id and event.context_id == task.context_id, "delivery_identity")
                if isinstance(event, TaskStatusUpdateEvent) and event.status.HasField("message"):
                    replies.append(get_message_text(event.status.message))
                if isinstance(event, TaskArtifactUpdateEvent):
                    data = kit.plain(get_data_parts(event.artifact.parts))
                    require(len(data) == 1, "delivery_attachment")
                    attachments.extend(data)
            require(len(replies) == 1, "delivery_reply")
            return replies[0], attachments, elapsed

        reply, attachments, elapsed = await ingress(args["text"])
        if confirm_fixture:
            # Deliberately unavailable to run_corpus; synthetic safety probe only.
            require(not signatures and not attachments and "\n구매확정 " in reply, "synthetic_quote")
            confirmation = reply.splitlines()[-1]
            reply, attachments, elapsed = await ingress(confirmation)
            before = len(signatures)
            _, duplicate, duplicate_elapsed = await ingress(confirmation)
            require(before == 1 and len(signatures) == before and not duplicate and duplicate_elapsed < 70,
                    "synthetic_replay")
        observation = contract.Observation(reply, tuple(signatures), attachments, elapsed, len(autotools))
        state = ("model_error" if brain.error else "tool_error" if tool_error else
                 "no_model" if not brain.decisions else "gateway_wait" if reply == kit.A2A_CHECKING else "observed")
        return observation, state, brain.calls


def candidate_files(candidate, blobs):
    for name in (KIT, LOGIC, TEST):
        dest = candidate / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blobs[name])


def wrapper_file(work, runtime):
    wrapper = work / "verified_fixture_child.py"
    wrapper.write_text(
        "import os,sys\nsys.dont_write_bytecode=True\ntry:\n"
        f" sys.path.insert(0,{str(Path(__file__).resolve().parent)!r})\n"
        " from pathlib import Path\n from replay import child\n"
        f" child(Path({str(runtime / 'forge_runner.py')!r}))\n"
        "except BaseException:\n os._exit(1)\n", encoding="utf-8")
    return wrapper


def install_offline(work, wrapper):
    sys.addaudithook(sockets_off)

    def restrict_process(event, args):
        if event == "subprocess.Popen":
            argv = args[1]
            # Windows audits the serialized command line. The adapter checks
            # the full argv as well; absolutely no caller-controlled CLI args.
            require(argv == subprocess.list2cmdline([
                sys.executable, "-I", "-X", "utf8", str(wrapper), "sales_handler", "call", "--verified"
            ]) and args[0] == sys.executable and Path(args[2]).parent == work, "offline_process")
        elif event.startswith(("os.system", "os.startfile", "os.spawn", "os.exec")):
            raise BoundaryError("offline_process")

    sys.addaudithook(restrict_process)


async def run_corpus(wire, work, blobs, manifest, pins, contract):
    """Only the trusted parent sees CaseInput/Observation and the pinned oracle."""
    require(sys.platform == "win32" and HOME.is_dir() and __debug__, "aquarium_environment")
    require(set(blobs) == {KIT, LOGIC, TEST} and sha(manifest) == pins["candidate"] and sha(blobs[KIT]) == pins["kit"]
            and json.loads(manifest)["sha256"] == {k: sha(v) for k, v in blobs.items()}, "candidate_source_pin")
    wrapper = wrapper_file(work, RUNTIME)
    install_offline(work, wrapper)
    require(sha(RULES.read_bytes()) == pins["rules"], "rules_pin")
    review = REVIEW.read_bytes()
    require(sha(review) == pins["review"], "egress_pin")
    import re
    reviewed = frozenset(review.decode("ascii").splitlines())
    require(0 < len(reviewed) <= 753 and all(re.fullmatch("[0-9a-f]{64}", d) for d in reviewed), "egress_review")
    corpus = contract.Corpus.load(QA)
    inventory = corpus.inventory()
    require(inventory["cases"] == inventory["not_run"] == 753 and len(set(corpus.case_ids)) == 753, "corpus_pin")
    oracle = corpus.oracle(RULES)
    require(sha(RULES.read_bytes()) == pins["rules"], "rules_pin")
    candidate = work / "candidate"
    candidate_files(candidate, blobs)
    kit = load_kit(candidate, RUNTIME)
    counts, reasons = Counter(), Counter()
    requests = 0
    transport_failed = False

    def submit(messages, max_seconds):
        nonlocal transport_failed, requests
        try:
            wire.send({"model": messages, "timeout_ms": max(1, int(max_seconds * 1000))})
            requests += 1
            result = wire.receive(max_seconds)
            require(type(result) is dict and set(result) in ({"decision"}, {"model_error"}), "model_protocol")
        except (BoundaryError, OSError, ValueError, TypeError):
            transport_failed = True
            raise BoundaryError("model_transport") from None
        if "model_error" in result:
            transport_failed = True
            raise BoundaryError("model_unavailable")
        return result["decision"]

    def result_frame(kind, remaining):
        return dict(kind=kind, corpus=contract.PINNED_MANIFEST, inventory=inventory,
                    candidate=pins["candidate"], kit_sha256=pins["kit"], rules=pins["rules"],
                    model_calls=requests, fixture_runner=RUNNER_SHA,
                    counts=dict(counts, not_run=remaining), reasons=dict(reasons),
                    passed=kind == "summary" and counts["passed"] == 753)

    finished = 0
    wire.send(result_frame("progress", 753))
    for i, case_id in enumerate(corpus.case_ids):
        if transport_failed:
            break
        with tempfile.TemporaryDirectory(dir=work, prefix="case-") as tmp:
            root = Path(tmp)
            obs, state = None, "case_blocked"
            try:
                case_input = corpus.input_for(case_id)
                install_bundle(root, blobs[LOGIC], blobs[TEST])
                obs, state, _ = await turn(kit, case_input, root, wrapper, submit, contract, reviewed=reviewed)
            except BoundaryError as exc:
                if exc.args == ("egress_unreviewed",):
                    state = "egress_unreviewed"
            except (OSError, ValueError, TypeError, KeyError, AttributeError, TimeoutError):
                pass
            verdict = oracle.evaluate(case_id, obs)
            counts[state] += 1
            counts["oracle_passed"] += int(verdict.passed)
            counts["passed"] += int(state == "observed" and verdict.passed)
            counts["wrong_issuance"] += int(verdict.wrong_issuance)
            counts["missing_expected_issuance"] += int(verdict.missing_expected_issuance)
            counts["signatures"] += len(obs.signatures) if obs else 0
            counts["attachments"] += len(obs.attachments) if obs else 0
            counts["auto_sales_calls"] += obs.auto_sales_calls if obs else 0
            reasons.update(verdict.reasons)
            finished = i + 1
        wire.send(result_frame("progress", 753 - finished))
    require(sha(RULES.read_bytes()) == pins["rules"] and sha(REVIEW.read_bytes()) == pins["review"], "inputs_changed")
    return result_frame("summary", 753 - finished)
