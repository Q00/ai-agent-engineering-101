"""Build the inactive conversation checkout candidate without touching active files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


STAGE = Path(__file__).resolve().parent
REPO = STAGE.parents[4]
QUOTE_STAGE = STAGE.with_name("quote_only_release")
QUOTE_BUILDER = "68d07aa0058eae6bb6f707c5e56c44b5cd9a5cad"
KIT = "kit/agent_kit.py"
LOGIC = "tools/sales_handler/logic.py"
TEST = "tools/sales_handler/test.py"
QUOTE_HASHES = {
    KIT: "2c7f9ca3aa3863cfef17c310132b07ffd83bb94b34b9916bade8028c9794555a",
    LOGIC: "725c191225ebc6177f63d6db9ffb58980e938dce2359fa2d1f914419702652ae",
    TEST: "f663fdd8377d9689569b8215ffa3366ff311c1d5dcccf5e59e3e16ef8f50f73c",
}
MARKER = 'CONVERSATION_CHECKOUT = "v1"'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def quote_sources():
    path = QUOTE_STAGE / "build_candidate.py"
    ref = f"{QUOTE_BUILDER}:{path.relative_to(REPO).as_posix()}"
    raw = subprocess.check_output(["git", "cat-file", "blob", ref], cwd=REPO)
    ns = dict(__file__=str(path), __name__="pinned_quote_builder")
    exec(compile(raw, ref, "exec"), ns)
    result = {}
    for path, change in ((KIT, ns["kit_changes"]), (LOGIC, ns["logic_changes"]), (TEST, ns["test_changes"])):
        base = ns["git_bytes"](path)
        if digest(base) != ns["SOURCES"][path]:
            raise ValueError(f"production baseline mismatch: {path}")
        text = change(base.decode("utf-8"))
        if digest(text.encode("utf-8")) != QUOTE_HASHES[path]:
            raise ValueError(f"quote-only candidate mismatch: {path}")
        result[path] = text
    return result


def edit(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one anchor: {old!r}")
    return text.replace(old, new, 1)


def splice(text, start, end, replacement):
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"expected exactly one pair: {start!r}, {end!r}")
    a = text.index(start)
    b = text.index(end, a)
    return text[:a] + replacement + text[b:]


# Bind the private authorization to the exact runner call capability, not to a
# public argument or to the customer-facing marker. The verified runner stays unchanged.
PROOF = '''def _checkout_proof(cap, task, buyer, text, terms):
    body = json.dumps([task, buyer, text, terms], sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac.new(cap.encode("ascii"), body, hashlib.sha256).hexdigest()


'''


def kit_changes(text, logic_sha):
    text = edit(text, "import hashlib\n", "import hashlib\nimport hmac\n")
    text = edit(text, 'WAITING_RESERVED = {"_waiting_text",', 'WAITING_RESERVED = {"_checkout_auth", "_waiting_text",')
    text = edit(text, "    def grant(self, tool, perm, seconds):", """    def grant(self, tool, perm, seconds, *, checkout_guard=None):
        if tool == "sales_handler" and checkout_guard is None:
            return None""")
    text = edit(text, '"sent": []}', '"sent": [], "checkout_guard": checkout_guard}')
    text = edit(text, '        if op == "sign":\n            return base64.b64encode(key.sign(mk.canon(req["obj"]))).decode()',
                '''        if c["tool"] == "sales_handler":
            guard_checkout = c.get("checkout_guard")
            if op != "sign_jwt" or role != "shop" or not guard_checkout or not isinstance(req.get("payload"), dict):
                raise PermissionError("sales signing requires a conversation confirmation")
            return guard_checkout(req["payload"], lambda: mk.jwt_sign(key, req["payload"]))
        if op == "sign":
            return base64.b64encode(key.sign(mk.canon(req["obj"]))).decode()''')
    text = edit(text, "             defer_if=None, manager_waiting=None):",
                "             defer_if=None, manager_waiting=None, checkout_guard=None):")
    text = splice(text, '        quote_protocol = (name == "sales_handler"', '        req = {"args": args or {}', f'''        cap = None
        if name == "sales_handler":
            if hashlib.sha256(snap.as_bytes()["logic.py"]).hexdigest() != {logic_sha!r}:
                return {{"ok": False, "error": "Incompatible conversation sales tool", "_handler": provenance}}
            if handler_kind is not None or manager_waiting is None:
                return {{"ok": False, "error": "Sales require a bound conversation turn", "_handler": provenance}}
            if not quote_only:
                if sales_mode != "issue" or checkout_guard is None or _terms(args) is None:
                    return {{"ok": False, "error": "Purchase confirmation required", "_handler": provenance}}
                cap = self.ctx["signer"].grant(name, perm, timeout, checkout_guard=checkout_guard)
                if not cap:
                    return {{"ok": False, "error": "Signing unavailable", "_handler": provenance}}
        else:
            cap = self.ctx["signer"].grant(name, perm, timeout)
''')
    text = edit(text, '                                         "text": live["_waiting_text"]}',
                '''                                         "text": live["_waiting_text"]}
                if cap and name == "sales_handler":
                    req["args"]["_checkout_auth"] = _checkout_proof(
                        cap, live["task_id"], live["_waiting_from"], live["_waiting_text"], _terms(args))''')
    text = edit(text, "    def call(self, name, args, *, deadline=None, handler_kind=None, manager_waiting=None):",
                "    def call(self, name, args, *, deadline=None, handler_kind=None, manager_waiting=None, checkout_guard=None):")
    text = edit(text, "                       manager_waiting=manager_waiting)",
                "                       manager_waiting=manager_waiting, checkout_guard=checkout_guard)")
    text = edit(text, "class Event:\n", PROOF + (STAGE / "turns.inc").read_text(encoding="utf-8") + "\n\n\nclass Event:\n")
    text = edit(text, "        self.claim, self.checkout_offer = None, None", "        self.claim, self.checkout_turn = None, None")
    text = edit(text, '        call_args = strip_waiting_args(args)\n        hint = call_args.get("to")',
                '''        if args.get("mode") != "quote":
            return {"ok": False, "error": "Only quotes can be requested here; the customer confirms directly."}
        call_args = strip_waiting_args(args)
        hint = call_args.get("to")''')
    text = edit(text, "            ev = candidates[0]\n            sender =",
                '''            ev = candidates[0]
            if ev.checkout_turn is None:
                return {"ok": False, "error": "No bound conversation turn."}
            turns, lease = ev.checkout_turn
            sender =''')
    text = edit(text, 'if not any(ev is current for current in self._waiting_customers()) or not isinstance(ev.text, str):',
                'if not any(ev is current for current in self._waiting_customers()) or not turns.live(lease):')
    text = edit(text, '"_waiting_text": ev.text, "_waiting_from": sender}', '"_waiting_text": lease["text"], "_waiting_from": sender}')
    text = splice(text, "        safe = _model_safe(out)\n", "    def reply(self, args):", '''        result = out.get("result") if out.get("ok") else None
        quote = _terms(result.get("quote")) if isinstance(result, dict) and result.get("ok") is True else None
        if quote is None or "data" in result:
            return {"ok": False, "error": "No current quote. Clarify the item or grade and do not claim issuance."}
        with self.pending_lock:
            if self.pending.get(ev.id) is not ev or ev.done.is_set() or not turns.live(lease):
                return {"ok": False, "error": "Customer is no longer waiting."}
            quote["confirm"] = _CONFIRM + secrets.token_hex(8)
            ev.answer = {"reply": _quote_reply(quote), "state": "input_required", "_quote": quote}
            ev.done.set()
            self.pending.pop(ev.id, None)
        return {"ok": True, "message": "The kit answered the customer with the current quote."}

''')
    text = splice(text, "            if ref is not None:\n", "            ev.done.set()\n            self.pending.pop(ev.id, None)\n            return \"sent\"",
                  '''            if ref is not None or "구매확정" in text or _claim_without_checkout(text):
                return "error: only the kit can send purchase instructions or a checkout."
            ev.answer = {"reply":text,"data":data,"state":state}
''')
    text = splice(text, '                         "For a price inquiry,', '                        {"role": "user", "content": self.context(waiting)},',
                  '''                         "Use shop_inventory for information only. When SKU and grade are clear and the customer "
                         "asks a price or wants to buy, call sales_handler with mode=quote, the waiting task_id, sku, "
                         "grade and quantity=1. Never guess; clarify ambiguous terms. The kit sends the customer quote "
                         "and handles confirmation itself; do not send any purchase instructions or call issue."},
''')
    text = edit(text, "    histories = {}\n\n    class Agent", "    histories = {}\n    checkout_turns = CheckoutTurns()\n\n    class Agent")
    text = splice(text, "            answer, why, handler = None, None, None\n", "        async def cancel(self, context, event_queue):",
                  (STAGE / "a2a_answer.inc").read_text(encoding="utf-8") + "\n\n")
    return edit(text, "            task = context.current_task\n            await TaskUpdater",
                "            task = context.current_task\n            checkout_turns.cancel((task.id, task.context_id))\n            await TaskUpdater")


def logic_changes(text):
    text = edit(text, "import hashlib\n", "import hashlib\nimport hmac\n")
    text = edit(text, 'QUOTE_PROTOCOL = "quote-only-v1"', MARKER + "\n" + PROOF.rstrip())
    text = edit(text, "    if not quote_only and _REFUSE_CHECKOUT_RE.search(text):\n        return _fail(\"손님 발급 거절\")",
                '''    if not quote_only:
        cap = getattr(kit, "_cap", None)
        proof = args.get("_checkout_auth")
        terms = dict(sku=sku, grade=grade, quantity=args.get("quantity"), price=ask)
        if (getattr(kit, "waiting_manager", False) is not True or not isinstance(cap, str) or not cap.isascii()
                or not cap or not isinstance(proof, str) or not re.fullmatch(r"[0-9a-f]{64}", proof)
                or ask is None or not sku or args.get("reissue") or not re.fullmatch(r"구매확정 [0-9a-f]{16}", text)
                or not hmac.compare_digest(proof, _checkout_proof(cap, task, buyer, text, terms))):
            return _fail("대화의 구매확정이 필요합니다.")''')
    text = edit(text, '    existing_uid = next((k for k, v in holds.items() if v.get("buyer") == buyer and v.get("task") == task), None)',
                '''    if any(v.get("task") == task for v in holds.values()):
        return _fail("이 대화에 유효한 예약이 이미 있습니다.")''')
    text = edit(text, '''    if existing_uid and (holds[existing_uid].get("sku") != sku or holds[existing_uid].get("grade") != grade):
        return _fail("이미 다른 상품 결제서가 발급됨")

''', "")
    text = edit(text, '(u.get("unit") in holds and u.get("unit") != existing_uid)', 'u.get("unit") in holds')
    text = edit(text, '0 if u.get("unit") == existing_uid else 1, ', '')
    text = edit(text, "        if ask is not None and ask != p:\n            continue",
                "        if ask != p:\n            break")
    text = edit(text, '    jwt_token = kit.sign_jwt(payload, "shop")\n', "")
    return edit(text, "    except Exception:\n        pass\n\n    hl_str =",
                '''    except Exception:
        return _fail("예약하지 못해 결제서를 발급하지 않았습니다.")
    # A failed or ambiguous signature retains its short hold; do not retry signing.
    jwt_token = kit.sign_jwt(payload, "shop")

    hl_str =''')


def build(output):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"new output directory required: {output}")
    # Never write into any other repository path. External scratch is also permitted.
    if output.is_relative_to(REPO) and not output.is_relative_to(STAGE):
        raise ValueError("output inside the repo must be under conversation_checkout")
    sources = quote_sources()
    sources[LOGIC] = logic_changes(sources[LOGIC])
    sources[KIT] = kit_changes(sources[KIT], digest(sources[LOGIC].encode("utf-8")))
    sources[TEST] = splice(sources[TEST], "def test(run=None, kit=None):", 'if __name__ == "__main__":',
                           (STAGE / "sales_test.inc").read_text(encoding="utf-8") + "\n\n")
    files = {}
    for path, text in sources.items():
        raw = text.encode("utf-8")
        compile(raw, path, "exec")
        files[path] = raw
    output.mkdir(parents=True, exist_ok=False)
    for path, raw in files.items():
        dest = output / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    manifest = {"quote_builder": QUOTE_BUILDER, "quote_inputs": QUOTE_HASHES,
                "sha256": {path: digest(raw) for path, raw in files.items()},
                "legacy_753_status": "required_not_run"}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    print(json.dumps(build(parser.parse_args().out), indent=2))
