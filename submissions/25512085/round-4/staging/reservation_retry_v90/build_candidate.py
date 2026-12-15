"""Build inactive reservation-retry files from exact Git v90 bytes (no activation)."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
ROUND = "submissions/25512085/round-4"
BASE = "df87e54500b6ec4529d67171e263562eeb8f42f1"
BUNDLE = "e4e5612cc81ec1a883b6a50e9cc22eafe45020c6a6419cff9238878387e04947"
PINS = {
    "kit/agent_kit.py": "e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db",
    "tools/sales_handler/logic.py": "819c0abe74debbda6067b048e9f9ef361e347c9dacf5672136f958ef11484280",
}

# Broad detection blocks mixed/changed requests too; pointing to an old
# attachment separately requires a full-match allowlist and no purchase data.
RETRY = r"""
_RETRY = re.compile(
    r"(?:결제서|checkout|첨부(?:파일)?)[\s\S]{0,80}"
    r"(?:다시|재전송|재발급|재첨부|한\s*번\s*더|어디|못\s*(?:받|봤|찾)|안\s*(?:왔|보여|받))"
    r"|(?:다시|재전송|재발급|재첨부|한\s*번\s*더)[\s\S]{0,40}(?:결제서|checkout|첨부(?:파일)?)"
    r"|^\s*(?:다시\s*(?:보내|첨부해|전송해)|재전송|resend)(?:\s*(?:줘|주세요|please))?[.!?]?\s*$"
    r"|\bresend\b[\s\S]{0,50}\b(?:invoice|checkout|attachment)\b",
    re.I,
)
"""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git_bytes(path):
    return subprocess.check_output(["git", "show", f"{BASE}:{ROUND}/{path}"], cwd=REPO)


def verify_bundle_identity():
    # permission.yml bytes are not in this tree; its original digest is in
    # the Git manifest. Recompute the bundle without trusting its stale logic/test fields.
    record = json.loads(git_bytes("tools/sales_handler/forge.json"))
    bundle = {"name": "sales_handler", "version": 90, "sha256": {
        "permission.yml": record["sha256"]["permission.yml"],
        "logic.py": PINS["tools/sales_handler/logic.py"],
        "test.py": sha(git_bytes("tools/sales_handler/test.py")),
    }}
    if sha(json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode("utf-8")) != BUNDLE:
        raise ValueError("v90 bundle identity mismatch")


def pinned(path):
    raw = git_bytes(path)
    if sha(raw) != PINS[path]:
        raise ValueError(f"not exact v90: {path}")
    return raw.decode("utf-8")


def replace(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"v90 anchor mismatch: {old[:100]}")
    return src.replace(old, new)


def sales(src):
    src = replace(src, '_REG_BUYER =', RETRY + '\n_REG_BUYER =')
    src = replace(src, '''    sku, query, grade, ask, err = _parse_checkout_args(args)''', '''    if _RETRY.search(text):
        return _fail("기존 결제서 확인 요청에는 새 발급이나 예약 연장을 하지 않습니다.")

    now_ts = _now()
    # Missing is a fresh book. Corrupt or unreadable is not an empty book.
    try:
        with open(RESERVE_FILE, "r", encoding="utf-8-sig") as f:
            book = json.load(f)
        if not isinstance(book, dict):
            raise ValueError("invalid reservations")
    except FileNotFoundError:
        book = {}
    except (OSError, ValueError, RecursionError):
        return _fail("예약 상태를 확인하지 못해 새 결제서를 발급하지 않았습니다.")
    holds = _clean_reservations(book, now_ts)
    if any(v.get("task") == task for v in holds.values()):
        return _fail("이 요청에서 새 결제서 발급이나 예약 연장은 하지 않았습니다. 예약이 남아 있다면 기존 만료 후 다시 확인해 주세요.")

    sku, query, grade, ask, err = _parse_checkout_args(args)''')
    src = replace(src, '''    now_ts = _now()
    try:
        units = _fetch_inventory(kit)''', '''    try:
        units = _fetch_inventory(kit)''')
    src = replace(src, '''    holds = _clean_reservations(_read_json(RESERVE_FILE, {}), now_ts)
    existing_uid = next((k for k, v in holds.items() if v.get("buyer") == buyer and v.get("task") == task), None)
''', '')
    src = replace(src, '''    if existing_uid and (holds[existing_uid].get("sku") != sku or holds[existing_uid].get("grade") != grade):
        return _fail("이미 다른 상품 결제서가 발급됨")

''', '')
    src = replace(src, '(u.get("unit") in holds and u.get("unit") != existing_uid)', 'u.get("unit") in holds')
    src = replace(src, '0 if u.get("unit") == existing_uid else 1, ', '')
    src = replace(src, '''    jwt_token = kit.sign_jwt(payload, "shop")
    holds[uid]''', '''    # Persist before asking the signer. A signer timeout is ambiguous: do not
    # erase the hold and permit a second signing attempt during its lifetime.
    if until <= _now():
        return _fail("예약 시각이 지나 새 결제서를 발급하지 않았습니다.")
    holds[uid]''')
    src = replace(src, '''        _write_json_atomic(RESERVE_FILE, RESERVE_TMP, holds)
    except Exception:
        pass
''', '''        _write_json_atomic(RESERVE_FILE, RESERVE_TMP, holds)
    except Exception:
        return _fail("예약을 저장하지 못해 새 결제서를 발급하지 않았습니다.")
    try:
        jwt_token = kit.sign_jwt(payload, "shop")
    except Exception:
        return _fail("결제서 결과를 확인하지 못했습니다. 예약 연장이나 재시도 없이 기존 만료 후 다시 확인해 주세요.")
''')
    return replace(src, '''        return _issue_checkout(args, kit)''', '''        # Keep the kernel lock in the writer (not its parent), so even an
        # orphaned child cannot race a second read/modify/write transaction.
        try:
            writer = open(RESERVE_FILE + ".retry.lock", "rb")
        except OSError:
            return _fail("예약 잠금을 확인하지 못했습니다.")
        with writer:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(writer.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(writer.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return _fail("다른 예약을 처리 중입니다. 지금은 새 결제서 발급이나 예약 연장을 하지 않았습니다.")
            return _issue_checkout(args, kit)''')


def kit(src, sales_src, sales_sha):
    fragment = (HERE / "kit_fragment.py").read_text(encoding="utf-8")
    keys, = [n.value for n in ast.parse(sales_src).body if isinstance(n, ast.Assign)
             and [t.id for t in n.targets if isinstance(t, ast.Name)] == ["SKU_KEYS"]]
    src = replace(src, 'def agent_app(root, name, mind, toolbox, public):',
                  RETRY + f'\n_V90_SKU_KEYS = {ast.literal_eval(keys)!r}\n' + fragment
                  + '\n\ndef agent_app(root, name, mind, toolbox, public):')
    src = replace(src, '''                # Private runner input from the dispatcher callback, never model/tool args.
''', f'''                if snap.sha != "{sales_sha}":
                    return {{"ok": False, "error": "예약 보호용 판매 번들이 일치하지 않습니다.", "_handler": provenance}}
                # Stable lock inode; the child opens it read-only and locks it.
                with (self.root / "reserved_units.json.retry.lock").open("ab"):
                    pass
                # Private runner input from the dispatcher callback, never model/tool args.
''')
    src = replace(src, '''    histories = {}
''', '''    histories = {}
    delivered = {}  # artifact id -> (claim, task, context, hold identity); never stores a token

    class CheckoutResponseHandler(DefaultRequestHandler):
        async def on_message_send(self, params, context):
            context.state.pop(_DELIVERY, None)
            result = await super().on_message_send(params, context)
            delivery = context.state.pop(_DELIVERY, None)
            allowed = None
            if delivery and hasattr(result, "artifacts"):
                aid, mid, claim, buyer, tid, cid, identity = delivery
                current = _live_hold(root, tid, buyer)
                if (result.id == tid and result.context_id == cid and result.status.message.message_id == mid
                        and current
                        and _hold_identity(current) == identity
                        and any(a.artifact_id == aid and _checkout_artifact(a) for a in result.artifacts)):
                    allowed = aid
                    delivered[aid] = (claim, tid, cid, identity)
                    while len(delivered) > 300:
                        del delivered[next(iter(delivered))]
            return _visible_task(result, allowed)

        async def on_get_task(self, params, context):
            return _visible_task(await super().on_get_task(params, context))

        async def on_cancel_task(self, params, context):
            return _visible_task(await super().on_cancel_task(params, context))
''')
    src = replace(src, '''            h = _auto_sales_handler(root, toolbox)
''', '''            buyer = str(claim)[:60] if claim is not None else ""
            if _RETRY.search(text):
                # Never send a duplicate artifact, even if a claim string matches.
                live = _live_hold(root, task.id, buyer)
                pure = live and _same_retry_terms(text, live) and (
                    data is None or isinstance(data, dict) and set(data) == {"from"} and data["from"] == claim
                )
                # A long or mixed message can still ask where the first checkout is.
                # Point only to that previously returned response; never approve new terms.
                original = live and data is None and any(
                    delivered.get(a.artifact_id) == (claim, task.id, task.context_id, _hold_identity(live))
                    and _checkout_artifact(a) for a in task.artifacts
                )
                msg = ((_RETRY_ORIGINAL if pure else _RETRY_PREVIOUS_ONLY) + _RETRY_ACTIVE if original else
                       _RETRY_UNCONFIRMED + (" " + _RETRY_ACTIVE if live else _RETRY_LATER))
                await up.requires_input(up.new_agent_message(parts=[new_text_part(msg)]))
                return
            h = _auto_sales_handler(root, toolbox)
''')
    src = replace(src, '''                await up.add_artifact(parts=[new_data_part(answer["data"])], name="data")''', '''                artifact_id = None
                if _raw_checkout(answer["data"]):
                    artifact_id = secrets.token_hex(16)
                    live = _live_hold(root, task.id, buyer)
                    d = answer["data"]
                    if (answer.get("checkout_ref") and live and isinstance(d, dict) and _hold_identity(live)
                            == tuple(d.get(k) for k in ("unit", "sku", "grade", "price", "until"))):
                        context.call_context.state[_DELIVERY] = (
                            artifact_id, msg.message_id, claim, buyer, task.id, task.context_id, _hold_identity(live))
                await up.add_artifact(parts=[new_data_part(answer["data"])], name="data", artifact_id=artifact_id)''')
    return replace(src, 'handler = DefaultRequestHandler(agent_executor=Agent(),',
                   'handler = CheckoutResponseHandler(agent_executor=Agent(),')


def candidate():
    verify_bundle_identity()
    k, s = PINS
    sales_src = pinned(s)
    logic = sales(sales_src).encode("utf-8")
    files = {k: kit(pinned(k), sales_src, sha(logic)).encode("utf-8"), s: logic,
             "tools/sales_handler/test.py": git_bytes("tools/sales_handler/test.py")}
    for path, raw in files.items():
        compile(raw, path, "exec")
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_dir", type=Path, help="new scratch directory, must not exist")
    out = parser.parse_args().new_dir.resolve()
    if out.is_relative_to(REPO):
        parser.error("use a new scratch directory outside the repository")
    files = candidate()
    out.mkdir()
    for name, raw in files.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(raw)
    print(json.dumps({"base_git": BASE, "base_bundle_reference": BUNDLE,
                      "sha256": {name: sha(raw) for name, raw in files.items()}}, sort_keys=True))
