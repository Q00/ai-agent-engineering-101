#!/usr/bin/env python3
"""Deploy a new goal (agent.json) for lee-sungsoo within the meta-harness guardrails.

Usage: python3 ~/r4-v1/meta/deploy.py <version> <new agent.json> [tool to rebuild ...] [--check]
--eval H sets the deploy's evaluation window (`eval_h`, 1 to 6 h, default 2): the watchdog gives its kept verdict
after H hours. --hold H is kept as another name for --eval H; it no longer writes hold_until.
Owner 2026-12-03 ("이대로 풀기", Orca item 23): the 4-in-24 h check is gone, and the refusals for a deploy still being
watched and for an active hold are replaced by one rule: the newest deploy still being watched must have passed its
10-minute check (`check10_ok_at`, written by watchdog.py). hold_until in entries written before this rule (v1.51 to
v1.56) no longer blocks either (coordinator 12-03 18:10, msg_aebc8dec52d0).
New entries carry watch_rules: 5 (desk overload alerts and hard-failure rollback).
A deploy that drops a tool's verbatim block from the goal writes that block's sha256 into meta/pinned/manifest.json
(old file kept as manifest.json.bak-<version>-<time>), so watchdog.py keeps guarding the installed code by hash.
--limit-exception <version> is still accepted (it no longer has a check to skip). --hold-exception <version> skips only the refusals for a
deploy still being watched and for an active hold. Each needs --approved "<the owner's approval, naming the version>"
(owner 2026-12-03 14:46: exceptions are approved per version, replacing the earlier one-per-24 h rule), the value must
equal the version being deployed, and each is used once per version. The entry in deploys.json records
limit_exception / hold_exception: true and the approval text in limit_exception_why / hold_exception_why. Every other
check (supply window 90 s, refund block, [하지 않을 것], direct install same) stays.
Strategy deploys have a two-per-day cap measured from KST midnight. A marked error fix only bypasses that cap
and the queue gap when the draft and tool list match the queued item. Decisions are recorded for live attempts.
--check runs every guardrail and prints the plan without changing anything.
--by WHO names who deployed (the entry's `by`): the layer-2 meta agent passes `meta-agent`; Orca and hand deploys pass
`orca` or `hand`. Without it the entry says `external` (anyone but the meta agent, which always passes it). The limits
still count every deploy; `by` only shows who used the slots (autonomy casebook fix 1, 2026-12-03).
Guardrails: only the goal text may change; the [하지 않을 것] sentences and the refund code stay; one deploy at a
time until its 10-minute check passes; never inside a supply window or within 90 s of one. The current goal and tools are snapshotted first
(meta/snap/<current version>), so watchdog.py can roll back to them.

Direct install (owner decision 2026-12-03, "only when it equals the goal's text"): a tool on the rebuild list whose code
is in the new goal as a verbatim block ([<tool> logic.py, ...] and [<tool> test.py, ...]) is not left to the shop's
forge, because the shop model wrote its own code instead of the block in 2 of 3 such deploys. deploy.py writes the
block byte for byte into a staging folder in the kit's own layout (permission.yml, logic.py, test.py, forge.json),
runs the kit's test runner on it (market-kit/forge_runner.py, called the way the kit's forge calls it), and puts it
in agent/tools/<tool> only when the test passes and sha256 of logic.py and test.py equals sha256 of the goal's blocks.
The installed files are read back and compared again with the installed goal before the shop starts. One failure
stops the whole deploy; a failure after the shop was stopped is undone (old tools and goal back, shop started).
A tool on the list with no block in the goal is handled as before (retired, or forged by the shop). A tool whose
block differs from the installed logic must be on the list, so no block is left to the shop's forge.
The test runs with the offline placeholders of `agent_kit.py tools` (token "offline") and, for a tool with wallet
permission, a throwaway key made for that one test: deploy.py never reads the shop's keys or tokens.
"""

import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "agent"))
import toolsource
import jail
import autonomy
import limits
import policy_ranges
import policy_store
import scoring
import startup_retry
import buy_deploy_check

HOME = os.path.expanduser("~/r4-v1")
AG = HOME + "/agent"
MD = HOME + "/meta"
KIT = HOME + "/market-kit"
PY = (
    HOME + "/.venv/bin/python"
)  # the kit's code (read and run, never changed) and its Python
MARK = "@@forge-result@@ "
FIXED = ("forge_tool", "read_tool", "reply", "write_note", "sleep")
BLOCK = r"\[%s logic\.py[^\]]*\]([^\n]*)\n(.*?)\n\[%s test\.py[^\]]*\]\n(.*?)(?=\n(?:\d+\) |\[|\n)|\Z)"
PERM_ITEM = re.compile(
    r"(network|write|identity|wallet|handles) \[([^\]]*)\]|(pay_limit|timeout) (\d+)"
)
FILES = ("permission.yml", "logic.py", "test.py")

# Orca deployment rules. Policy values cannot change the overlap clock.
TRADE_WATCH_S = 2 * 3600
STRUCTURAL_OVERLAP_S = 3600
TRADE_TOOLS = frozenset({"restock", "price_rule", "shop_desk", "card_writer", "forum_post", "policy"})
STRUCTURAL_TOOLS = frozenset({"memo", "customer_book", "refund_check"})

# The kit's Signer answers a tool's wallet calls with the shop's key. This stand-in answers a test with a key it makes
# for that test (same checks as Signer.do; a test never pays, as in the kit).
SIGNER = r"""
import base64, json, re, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import maroo, market_kit as mk
perm = json.loads(sys.argv[2]); cap = sys.argv[3]; key = maroo.Wallet.generate()
kit_source = Path(sys.argv[1], "agent_kit.py").read_text()
default_cap = int(re.search(r"(?m)^DEFAULT_PAY_LIMIT\s*=\s*([0-9_]+)", kit_source)[1])


def do(q):
    op, role = q.get('op'), q.get('role')
    if q.get('cap') != cap:
        raise PermissionError('no wallet capability for this call')
    if op not in (perm.get('wallet') or []):
        raise PermissionError(f'permission.wallet does not include {op!r}')
    if role not in (perm.get('identity') or []):
        raise PermissionError(f'permission.identity does not include {role!r}')
    if op == 'sign':
        return base64.b64encode(key.sign(mk.canon(q['obj']))).decode()
    if op == 'sign_jwt':
        return mk.jwt_sign(key, q['payload'])
    if op == 'pay' and q.get('testing'):
        if not 0 <= int(q['wei']) <= int(perm.get('pay_limit') or default_cap) * maroo.CREDIT_WEI:
            raise PermissionError('above permission.pay_limit')
        return '0x' + '0' * 64
    raise PermissionError(f'deploy.py only runs tests: no {op!r}')


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            out = {'result': do(json.loads(self.rfile.read(int(self.headers.get('content-length', '0')))))}
        except Exception as e:
            out = {'error': f'{type(e).__name__}: {e}'}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


s = HTTPServer(('127.0.0.1', 0), H); print(s.server_port, flush=True); s.serve_forever()
"""


def rd(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read_perm(text):
    """The permission of a goal sentence 'network [a, b], write [c], timeout 30.' as the object forge_tool takes."""
    perm = {}
    i = 0
    while True:
        m = PERM_ITEM.match(text, i)
        if not m:
            raise ValueError(
                "cannot read the permission sentence at: " + text[i : i + 40]
            )
        if m.group(1):
            perm[m.group(1)] = [x.strip() for x in m.group(2).split(",") if x.strip()]
        else:
            perm[m.group(3)] = int(m.group(4))
        i = m.end()
        if text.startswith(".", i):
            return perm
        if not text.startswith(", ", i):
            raise ValueError(
                "cannot read the permission sentence at: " + text[i : i + 40]
            )
        i += 2


def block(goal, tool):
    """The tool's verbatim block in the goal as {logic, test, perm, description}; None when the goal has no block."""
    m = re.search(BLOCK % (tool, tool), goal, re.S)
    if not m:
        return None
    prose = goal[
        goal.rfind("\n", 0, m.start() - 1) + 1 : max(0, m.start() - 1)
    ]  # the line above the block
    p = re.match(r"\d+\) %s(?: \([^)]*\))?: (.*)" % tool, prose, re.S)
    if not p:
        raise ValueError(
            'the line above the block is not its "N) %s: ..." description' % tool
        )
    perms = [
        read_perm(x)
        for src in (prose, m.group(1))
        for x in src.split("permission은 ")[1:]
    ]
    if not perms or any(x != perms[0] for x in perms):
        raise ValueError(
            'the goal has no "permission은 ..." sentence for it, or two that differ'
        )
    # What the shop sees in its tool list: the first sentences of the goal's description.
    d = " ".join(p.group(1).split()).split(" permission은 ")[0]
    return {
        "logic": m.group(2),
        "test": m.group(3),
        "perm": perms[0],
        "description": d
        if len(d) <= 300
        else d[: d.rfind(". ", 0, 300) + 1] or d[:300],
    }


def forge_errors(tool, b):
    """The checks the kit's forge_tool makes before it writes anything (Toolbox.forge)."""
    perm = b["perm"]
    errs = []
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", tool) or tool in FIXED:
        errs.append(
            "name must be lowercase letters, digits and _, and not a fixed move"
        )
    if "def run" not in b["logic"] or "def test" not in b["test"]:
        errs.append(
            "logic must define run(args, kit) and test must define test(run, kit)"
        )
    if [r for r in perm.get("identity") or [] if r not in ("shop", "buyer")]:
        errs.append("identity may be shop and buyer")
    for w in perm.get("write") or []:
        if (
            os.path.isabs(w)
            or ".." in w.split("/")
            or w.endswith(".key")
            or w.startswith(("tools", ".kit"))
        ):
            errs.append(
                "write paths stay inside the agent directory, outside tools/ and .kit/, and are not keys: "
                + w
            )
    if any("/" in h or ":" in h for h in perm.get("network") or []):
        errs.append("permission.network is a list of host names")
    return errs


def permission_yml(name, description, perm, version, replaces):
    """The same text as the kit's write_permission."""
    val = lambda v: (
        "[" + ", ".join(str(x) for x in v) + "]" if isinstance(v, list) else str(v)
    )
    lines = [
        f"name: {name}",
        "description: " + " ".join(str(description).split())[:600],
        "permission:",
    ]
    lines += [
        f"  {k}: {val(perm[k])}"
        for k in (
            "network",
            "write",
            "identity",
            "wallet",
            "pay_limit",
            "timeout",
            "handles",
            "exec",
        )
        if k in perm and perm[k] not in (None, [], "")
    ]
    lines += ["logic: logic.py", "test: test.py", f"version: {version}"] + (
        [f"replaces: {replaces}"] if replaces else []
    )
    return "\n".join(lines) + "\n"


def shop_ctx():
    """What the running kit passes to a tool, from run.sh, the kit's log (wallet addresses are public) and the kit's code."""
    s = open(HOME + "/run.sh").read()
    arg = lambda k: re.search(r"--%s (\S+)" % k, s).group(1)
    adr = {}
    for ln in open(AG + "/logs/agent-kit.log", encoding="utf-8", errors="replace"):
        m = re.search(r"\[maroo\] shop wallet (0x\w+), buyer wallet (0x\w+)", ln)
        if m:
            adr = {"shop": m.group(1), "buyer": m.group(2)}
    return {
        "market": arg("market").rstrip("/"),
        "name": arg("name"),
        "shop_url": arg("public-url").rstrip("/"),
        "deny_ports": [int(arg("app"))] if "--app " in s else [],
        "addresses": adr,
        "roles": ["buyer"]
        if "--buyer-only" in s
        else ["buyer", "shop"]
        if "--with-buyer" in s
        else ["shop"],
        "kit": re.search(
            r'^KIT_VERSION = "([^"]+)"', open(KIT + "/agent_kit.py").read(), re.M
        ).group(1),
    }


def kit_test(d, perm, ctx, test_root=None):
    """Run d/test.py the way the kit's forge does (Toolbox.run, mode test): forge_runner.py in its own process."""
    test_root = test_root or AG
    timeout = max(5, min(int(perm.get("timeout") or 30), 180))
    cap = secrets.token_hex(16)
    sg = None
    env = {
        k: os.environ[k]
        for k in (
            "PATH",
            "HOME",
            "LANG",
            "LC_ALL",
            "TMPDIR",
            "SSL_CERT_FILE",
            "REQUESTS_CA_BUNDLE",
        )
        if k in os.environ
    }
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        if perm.get("wallet"):
            sg = subprocess.Popen(
                [PY, "-I", "-c", SIGNER, KIT, json.dumps(perm), cap],
                stdout=subprocess.PIPE,
                text=True,
            )
            port = int(sg.stdout.readline())
        req = {
            "args": {},
            "market": ctx["market"],
            "name": ctx["name"],
            "root": test_root,
            "shop_url": ctx["shop_url"],
            "entities": ctx["roles"],
            "deny_ports": ctx["deny_ports"],
            "deny_hosts": [],
            "addresses": ctx["addresses"],
            "tokens": {
                r: "offline" for r in perm.get("identity") or [] if r in ctx["roles"]
            },
            "signer": f"http://127.0.0.1:{port}/" if sg else None,
            "cap": cap if sg else None,
        }
        p = subprocess.run(
            [PY, "-I", KIT + "/forge_runner.py", d, "test"],
            input=json.dumps(req),
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=test_root,
            env=env,
            encoding="utf-8",
        )
        line = next(
            (x for x in reversed(p.stdout.splitlines()) if x.startswith(MARK)), None
        )
        return (
            json.loads(line[len(MARK) :])
            if line
            else {
                "ok": False,
                "error": f"the tool printed no result (exit {p.returncode}): "
                + p.stderr[-300:],
            }
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timed out after {timeout} s"}
    finally:
        if sg:
            sg.terminate()


LOOK_LIVE_SAMPLE = {
    "book_state": ("stock", {}), "asks": ("asks", {}), "prices": ("prices", {}),
    "reserved": ("reserved", {}), "policy": ("policy", {}), "forum": ("forum", {}),
    "trend": ("trend", {}), "catalog": ("catalog", []), "competition": ("comparison", {}),
    "refunds_approved": ("approved", []), "refunds_done": ("done", []),
    "tool_experience.v3": ("experience", {}), "look": ("previous", {}),
}


def look_live_data_test(folder, root, ctx):
    """Render copied live data inside the installed kit runner with all grants empty."""
    root = Path(root)
    (root / "data").mkdir(parents=True)
    probe = root / "candidate"
    probe.mkdir()
    fixture = {"now": int(time.time()), "consolidated": (Path(AG) / "toolsrc/buy").is_dir()}
    for name, (key, default) in LOOK_LIVE_SAMPLE.items():
        source = Path(AG, "data", name + ".json")
        if source.is_symlink():
            raise ValueError(f"look live data check refused symlink: {name}")
        if source.is_file():
            target = root / "data" / source.name
            shutil.copyfile(source, target)
            fixture[key] = rd(target, default)
        else:
            fixture[key] = default
    source = Path(AG, "data/look_windows.jsonl")
    history = []
    if source.is_symlink():
        raise ValueError("look live data check refused symlink: look_windows")
    if source.is_file():
        sample = root / "data/look_windows.jsonl"
        shutil.copyfile(source, sample)
        for line in sample.read_text().splitlines()[-80:]:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                history.append(row)
    fixture["window_history"] = history
    fixture["window"] = fixture["previous"].get("window")
    fixture["leader"] = fixture["previous"].get("leader")
    fixture["leader_gap"] = fixture["previous"].get("leader_gap")
    (root / "live-look-fixture.json").write_text(json.dumps(fixture, ensure_ascii=False))
    shutil.copyfile(Path(folder, "logic.py"), probe / "logic.py")
    (probe / "permission.yml").write_text("name: look\npermission:\n  network: []\n  write: []\n")
    (probe / "test.py").write_text(
        "def test(run, kit):\n"
        "    import json\n"
        "    from pathlib import Path\n"
        "    fixture = json.loads(Path('live-look-fixture.json').read_text())\n"
        "    result = run({'dry': True, 'fixture': fixture}, kit)\n"
        "    assert isinstance(result, str) and len(result) <= 800\n"
        "    assert result.splitlines()[0] == 'OK' and '공급' in result\n"
        "    if type((fixture.get('window') or {}).get('opens_at')) is int and (fixture.get('window') or {})['opens_at'] > fixture['now']:\n"
        "        assert '열림까지' in result or '개장까지' in result\n"

        "    return {'characters': len(result), 'fixture_fields': len(fixture)}\n"
    )
    out = kit_test(str(probe), {}, ctx, str(root))
    if not out.get("ok"):
        raise ValueError(f"look live data dry run failed: {str(out.get('error'))[:300]}")
    return out["result"]


def order_live_data_test(folder, root, ctx):
    """Render a rice order plan from copied books and policy without quoting or paying."""
    root = Path(root)
    (root / "data").mkdir(parents=True)
    probe = root / "candidate"
    probe.mkdir()
    fixture = {"reserved": {}, "hist": [], "sold": [], "previous": {}}
    for name, key in (("stock", "inventory"), ("trend", "trend"), ("regulars", "regulars"),
                      ("asks", "asks"), ("catalog", "catalog"), ("policy", "policy")):
        source = Path(AG, "data", name + ".json")
        target = root / "data" / source.name
        if source.is_symlink():
            raise ValueError(f"order live data check refused symlink: {name}")
        shutil.copyfile(source, target)
        fixture[key] = json.loads(target.read_text())
    now = int(time.time())
    fixture["thresholds"] = fixture["policy"]["thresholds"]
    fixture["restock"] = {"open": True, "opens_at": now - 5, "closes_at": now + 175}
    (root / "order-fixture.json").write_text(json.dumps(fixture, ensure_ascii=False))
    shutil.copyfile(Path(folder, "logic.py"), probe / "logic.py")
    (probe / "permission.yml").write_text("name: restock\npermission:\n  network: []\n  write: []\n")
    (probe / "test.py").write_text(
        "def test(run, kit):\n"
        "    import json\n"
        "    from pathlib import Path\n"
        "    from types import SimpleNamespace\n"
        "    fixture = json.loads(Path('order-fixture.json').read_text())\n"
        "    fake = SimpleNamespace(token=lambda _: 'offline', market='')\n"
        "    result = run.native({'dry': True, 'selected': {'G08f8a849': 10}, 'fixture': fixture}, fake)\n"
        "    assert result['plan'][0]['qty'] == 10 and not result['log']\n"
        "    inventory = fixture['inventory']\n"
        "    rice = sum(r.get('sku') == 'G08f8a849' for r in inventory.get('units', []))\n"
        "    return {'rice_on_hand': rice, 'requested': 10, 'plan_qty': 10, 'fixture_fields': len(fixture)}\n"
    )
    out = kit_test(str(probe), {}, ctx, str(root))
    if not out.get("ok"):
        raise ValueError(f"order live data dry run failed: {str(out.get('error'))[:300]}")
    return out["result"]


def stats_live_copy(root):
    """Mirror only statistical inputs for the kit's read-only tool test."""
    root = Path(root)
    agent = root / "agent"
    (agent / "data").mkdir(parents=True)
    paths = (
        "agent/data/book.jsonl", "agent/data/catalog.json", "agent/data/demand.jsonl",
        "agent/data/tool_experience.v3.json", "agent/logs/react.jsonl",
        "meta/agent/cache/ledger_tail.jsonl", "meta/agent/sealed_ledger.py",
    )
    for name in paths:
        source, target = Path(HOME, name), root / name
        if source.is_symlink():
            raise ValueError(f"statistics input is a symlink: {name}")
        if source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    target = root / "meta/agent/harness/shop_stats.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    for name in ("shop_stats.py", "assortment.py"):
        source = Path(__file__).resolve().parent / "agent/harness" / name
        if source.is_file():
            shutil.copyfile(source, target.parent / name)
    proof_root = Path(AG, "data/archive/sealed")
    for proof in proof_root.iterdir() if proof_root.is_dir() and not proof_root.is_symlink() else ():
        if proof.name.isdigit() and proof.is_file() and not proof.is_symlink():
            target = agent / "data/archive/sealed" / proof.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(proof, target)
    return agent


def verify(d, goal_path, tool):
    """sha256 of the files in d against the tool's block in that goal file, and against d/forge.json (the kit's load check)."""
    b = block(json.load(open(goal_path)).get("goal", ""), tool)
    got = {f: sha(open(f"{d}/{f}", "rb").read()) for f in FILES}
    want = (
        {"logic.py": sha(b["logic"].encode()), "test.py": sha(b["test"].encode())}
        if b
        else {}
    )
    return {
        "logic": got["logic.py"],
        "goal_logic": want.get("logic.py"),
        "test": got["test.py"],
        "goal_test": want.get("test.py"),
        "same": bool(b)
        and all(got[f] == want[f] for f in want)
        and rd(d + "/forge.json", {}).get("sha256") == got,
    }


def stage(goal_path, rebuild, root, ver):
    """Write each block tool of the rebuild list to root/<tool> in the kit's layout, test it and compare it with the goal.
    Returns (tools ready to install, rebuild tools with no block in the goal, errors)."""
    goal = json.load(open(goal_path)).get("goal", "")
    blocks = limits.blocks(goal)
    direct = {}
    rest = []
    errs = []
    ctx = None
    for t in dict.fromkeys(re.findall(r"\[([a-z0-9_]+) logic\.py", goal)):
        if t not in rebuild:
            m = re.search(BLOCK % (t, t), goal, re.S)
            p = f"{AG}/tools/{t}/logic.py"
            if m and not (
                os.path.isfile(p)
                and open(p, encoding="utf-8", errors="replace").read().strip()
                == m.group(2).strip()
            ):
                errs.append(
                    f"the goal's {t} block differs from the installed logic (or the tool is missing): add {t} to the tool list"
                )
    for t in rebuild:
        try:
            b = block(goal, t)
            if b is None:
                rest.append(t)
                continue
            bad = forge_errors(t, b)
            size_error = limits.forge_block_size(t, blocks.get(t) or b)
            if size_error:
                bad.append(size_error)
            if bad:
                raise ValueError("; ".join(bad))
            ctx = ctx or shop_ctx()
            old = (
                re.search(
                    r"^version: (\d+)$",
                    open(f"{AG}/tools/{t}/permission.yml", encoding="utf-8").read(),
                    re.M,
                )
                if os.path.isfile(f"{AG}/tools/{t}/permission.yml")
                else None
            )
            n = int(old.group(1)) + 1 if old else 1
            d = f"{root}/{t}"
            os.makedirs(d)
            yml = permission_yml(
                t,
                b["description"],
                b["perm"],
                n,
                f"{t}@{old.group(1)}" if old else None,
            )
            for f, text in zip(FILES, (yml, b["logic"], b["test"])):
                with open(f"{d}/{f}", "wb") as fh:
                    fh.write(text.encode("utf-8"))
            out = kit_test(d, b["perm"], ctx)
            if not out.get("ok"):
                raise ValueError(
                    "its test failed in the kit's runner: "
                    + str(out.get("error"))[:300]
                )
            with open(
                d + "/forge.json", "w", encoding="utf-8"
            ) as fh:  # the record the kit asks for before it loads a tool
                fh.write(
                    json.dumps(
                        {
                            "tool": t,
                            "version": n,
                            "forged_at": int(time.time()),
                            "kit": ctx["kit"],
                            "sha256": {
                                f: sha(open(f"{d}/{f}", "rb").read()) for f in FILES
                            },
                            "direct": ver,
                        },
                        indent=1,
                    )
                )
            v = verify(d, goal_path, t)
            if not v["same"]:
                raise ValueError(
                    f"the staged files are not the goal's block (logic {v['logic'][:12]} vs {str(v['goal_logic'])[:12]}, "
                    f"test {v['test'][:12]} vs {str(v['goal_test'])[:12]})"
                )
            direct[t] = {
                "tool_version": n,
                "test_run": "passed",
                "permission": b["perm"],
                "description": b["description"],
                **v,
            }
        except Exception as e:
            errs.append(f"direct install of {t}: {type(e).__name__}: {e}")
    return direct, rest, errs


def exc_errs(kind, val, ver, approved, deps):
    """Errors of one --<kind>-exception: it must name this version, carry an approval naming it, and be its first use."""
    if val is None:
        return []
    e = []
    if val != ver:
        e.append(f"--{kind}-exception {val} does not match the version {ver}")
    if not approved or ver not in approved.split():
        e.append(f"--{kind}-exception needs --approved with the owner's approval naming {ver}")
    if any(d.get(kind + "_exception") and d.get("version") == ver for d in deps):
        e.append(f"a {kind} exception was already used for {ver}")
    return e


def clear_units(goal, now):
    """Goods units priced below cost by a goal's price_rule clearG2 (owner 2026-12-03 14:46), from data/stock.json:
    ({unit: cost}, the planned loss sum(cost - clearance floor) at this moment). The watchdog does not count the loss on
    these units, up to that sum, as a cash drop. Same floor as the price_rule block."""
    if "clearG2" not in goal:
        return {}, 0
    try:
        st = json.load(open(AG + "/data/stock.json"))
    except (OSError, ValueError):   # no stock file: no allowance is recorded
        return {}, 0
    values = policy_ranges.defaults()
    if policy_store.MARKER in goal or toolsource.CONSOLIDATED in goal:
        path = Path(AG, "data", "policy.json")
        try:
            policy = policy_store.read_policy(path)
            if not policy_ranges.errors(policy.get("thresholds")):
                values = policy["thresholds"]
        except (OSError, ValueError):
            pass  # The deployment data guard supplies the actionable error.
    return policy_store.goods_clearance(st, values, now)


def guard(cur, new, deps, now, ver=None, limit_exc=None, approved=None, migrated=False, transition=False):
    errs = []
    for k in set(cur) | set(new):
        if k != "goal" and cur.get(k) != new.get(k):
            errs.append(f"field {k} changed (only the goal may change)")
    g0, g1 = cur.get("goal", ""), new.get("goal", "")
    m = re.search(r"\[하지 않을 것\](.*)", g0, re.S)
    for s in re.split(r"(?<=[.,])\s*", m.group(1) if m else ""):
        s = s.strip(" .,\n")
        if len(s) > 3 and s not in g1:
            errs.append("a [하지 않을 것] item was removed: " + s[:40])

    def rb(
        g,
    ):  # the refund code: from its marker to the '6) book_check' section that follows it
        i = g.find("[refund logic.py")
        if i < 0:
            return ""
        j = g.find(
            "6) book_check", i
        )  # the tool list near the top also says '6) book_check'
        return g[i:j] if j > 0 else g[i:]

    if toolsource.MARKER in g0 or migrated:
        if not transition and toolsource.embedded_refunds(g0) != toolsource.embedded_refunds(g1):
            errs.append("a protected refund code block changed")
    elif rb(g0) != rb(g1):
        errs.append("the refund code block changed")
    errs += exc_errs("limit", limit_exc, ver, approved, deps)
    r = json.load(
        urllib.request.urlopen("https://market.ourolabs.ai/api/restock", timeout=20)
    )
    if limits.check_window(r, now):
        errs.append("supply window open or opening within 90 s")
    return errs


def watch_errs(deps, now):
    """The one-at-a-time rule (owner 2026-12-03): the newest watched deploy must have passed its 10-minute check.
    hold_until in entries written before the rule no longer blocks (the unlock covers v1.51 to v1.56 too)."""
    e = []
    top = next((d for d in reversed(deps) if d.get("status") == "watch"), None)
    if top and not top.get("check10_ok_at"):
        e.append(f"{top['version']} has not passed its 10-minute check yet (check10_ok_at, watchdog.py)")
    return e


def automatic_queue_fix(entry, draft):
    """Admit prepared Orca fixes and fast releases with a verified owner approval."""
    if not isinstance(draft, dict) or not isinstance(draft.get("goal"), str):
        return False
    fix = limits.deployment_kind(entry) in limits.FIX_KINDS
    if "owner_approval" in entry:
        return ((fix or entry.get("fast") is True)
                and not limits.check_queue_approval(entry, entry.get("tools") or [], draft))
    if fix and entry.get("draft_by") == "meta":
        import tool_management
        return tool_management.eligible(entry, draft, Path(AG))
    return fix and entry.get("draft_by") == "orca"


SEALED_V185_RECOVERY = {
    "approval": "msg_2389eb15a4e2",
    "approved_by": "Market expert",
    "rolled_back_version": "v1.88",
    "rolled_back_at": 1796627402,
    "restored_version": "v1.87",
    "timeout_at": 1796627164,
    "cause": "16:06:04 model HTTP response read timeout after a successful book_check; the next memo succeeded",
    "evidence": "agent/logs/agent-kit.log at 16:05:04–16:06:34 KST; runs/20261207-155243-799473/verify.json",
}


PRICE_NOTICE_RETRY = {
    "approval": "msg_06dd35ad574c",
    "rolled_back_version": "v1.105",
    "rolled_back_at": 1796712001,
    "restored_version": "v1.104",
    "draft_sha256": "3c8f9d06e88e80a6a6e8ea11835a06b91fc1c5be3e51fa97d579a4de6434f1b8",
}
PRICE_NOTICE_RETRY_TOOLS = ["plan", "score"]
PRICE_NOTICE_TRANSIENT = frozenset({"502", "503", "504", "5xx", "timeout"})


def price_notice_retry_calls(now, watchdog, events, boot):
    """Count the restored shop's latest ten minutes of model calls."""
    start = max(now - watchdog.CHECK10_S + 1, boot)
    calls = watchdog.model_calls(events, start, now + 1)
    return {
        "calls": calls["successes"] + calls["failures"],
        "desk_failures": sum(start <= ts <= now and kind in PRICE_NOTICE_TRANSIENT
                             for ts, kind in events),
    }


def price_notice_fast_recovery(entry, deploys, latest, meta):
    """Allow one byte-identical retry after the approved desk-only rollback."""
    recovery = PRICE_NOTICE_RETRY
    retry_version = "v1.105a"
    if (entry.get("rollback_recovery") != recovery or entry.get("tools") != PRICE_NOTICE_RETRY_TOOLS
            or entry.get("draft") != f"drafts/agent.{retry_version}.json"
            or entry.get("requires") != {"deployed": recovery["restored_version"],
                                         "check10": recovery["restored_version"]}
            or entry.get("fast") is not True or entry.get("error_fix") is not True
            or any(dep.get("version") == retry_version for dep in deploys)):
        return None, None
    try:
        raw = (Path(meta) / "agent" / entry["draft"]).read_bytes()
        draft = json.loads(raw)
    except (OSError, ValueError):
        return None, None
    if sha(raw) != recovery["draft_sha256"] or not automatic_queue_fix(entry, draft):
        return None, None

    restored_check = latest.get("check10") or {}
    restored_boot = (restored_check.get("model") or {}).get("kit_started_at") or 0
    if (latest.get("version") != recovery["restored_version"] or not restored_check.get("ok")
            or (latest.get("check10_ok_at") or 0) <= recovery["rolled_back_at"]
            or restored_boot < recovery["rolled_back_at"]):
        return None, None
    failed = next((dep for dep in reversed(deploys) if dep.get("version") == recovery["rolled_back_version"]
                   and dep.get("prev") == latest["version"] and dep.get("status") == "rolled_back"
                   and dep.get("rolled_back_at") == recovery["rolled_back_at"]), None)
    if not failed:
        return None, None
    incident = failed.get("check10") or {}
    judgment = incident.get("model_judgment") or {}
    counts = incident.get("model_check10_calls") or {}
    failures, successes = counts.get("failures", 0), counts.get("successes", 0)
    protected = incident.get("protected_tool_hashes") or {}
    reasons = failed.get("reason") or []
    if (incident.get("ok") is not False or incident.get("alive") is not True
            or incident.get("forge_ok") is not True or incident.get("book_problem")
            or incident.get("tools_missing") != [] or incident.get("direct_differs") != []
            or any(protected.get(name) is not True for name in ("refund", "refund_check", "shop_desk", "restock"))
            or judgment.get("reasons") != [] or judgment.get("hard_4xx") != 0
            or not failures > successes > 0 or failures != counts.get("desk_failures")
            or len(reasons) != 1 or not reasons[0].startswith("check10: ")):
        return None, None
    patch = draft[toolsource.PATCH]
    direct = failed.get("direct") or {}
    if set(patch) != set(direct) or any(
            record.get("test_run") != "passed" or record.get("same") is not True
            or any(record.get(key) != sha(patch[name][key].encode()) for key in ("logic", "test"))
            for name, record in direct.items()):
        return None, None

    import watchdog as model_watch

    now = int(time.time())
    events = model_watch.kit_events()
    if not events or not model_watch.alive():
        return None, None
    original_boot = (incident.get("model") or {}).get("kit_started_at")
    cutoff = incident.get("model_check10_until")
    if not original_boot or not cutoff or model_watch.model_health(events, now)["kit_started_at"] != restored_boot:
        return None, None
    original_failures = [kind for ts, kind in events if original_boot <= ts <= cutoff
                         and kind in model_watch.DESK_FAILURES | model_watch.CLIENT_FAILURES]
    if len(original_failures) != failures or any(kind not in PRICE_NOTICE_TRANSIENT for kind in original_failures):
        return None, None
    recent = price_notice_retry_calls(now, model_watch, events, restored_boot)
    if not recent["desk_failures"] * 5 < recent["calls"]:
        return None, None
    return failed, dict(recovery, restored_check10_at=latest["check10_ok_at"],
                        restored_kit_started_at=restored_boot, recent_model_calls=recent)


FORUM_ATTRIBUTION_RETRY = {
    "approval": "msg_9cc647788b39",
    "rolled_back_version": "v1.109",
    "rolled_back_at": 1796724040,
    "restored_version": "v1.107",
    "draft_sha256": "298294798b29b9785519cf3bd02887d19269a14ea8bb6c453f9d83c72d7c587d",
}


def forum_attribution_fast_recovery(entry, deploys, latest, meta):
    """Retry only the approved attribution draft after a full healthy restored boot."""
    recovery = FORUM_ATTRIBUTION_RETRY
    version = "v1.109a"
    prior = recovery["restored_version"]
    rollback_at = recovery["rolled_back_at"]
    if (entry.get("rollback_recovery") != recovery or entry.get("tools") != ["forum_post"]
            or entry.get("draft") != f"drafts/agent.{version}.json"
            or entry.get("requires") != {"deployed": prior, "check10": prior}
            or entry.get("fast") is not True or entry.get("error_fix") is not True
            or latest.get("version") != prior or any(d.get("version") == version for d in deploys)):
        return None, None
    failed = next((d for d in reversed(deploys) if d.get("version") == recovery["rolled_back_version"]
                   and d.get("prev") == prior and d.get("status") == "rolled_back"
                   and d.get("rolled_back_at") == rollback_at
                   and d.get("reason") == "meta agent: 10-minute deploy check failed"), None)
    if not failed or failed.get("meta_run") != "20261208-1850":
        return None, None
    try:
        raw = (Path(meta) / "agent" / entry["draft"]).read_bytes()
        draft = json.loads(raw)
    except (OSError, ValueError):
        return None, None
    if sha(raw) != recovery["draft_sha256"] or not automatic_queue_fix(entry, draft):
        return None, None
    record = (failed.get("direct") or {}).get("forum_post") or {}
    patch = (draft.get(toolsource.PATCH) or {}).get("forum_post") or {}
    if (record.get("test_run") != "passed" or record.get("same") is not True
            or any(record.get(k) != sha((patch.get(k) or "").encode()) for k in ("logic", "test"))):
        return None, None

    import watchdog as model_watch

    protected = ("refund", "refund_check", "shop_desk", "restock")
    verify = rd(Path(meta, "agent", "runs", failed["meta_run"], "verify.json"), {})
    model = verify.get("model") or {}
    boot = model.get("kit_started_at")
    checked = verify.get("ts")
    if (not boot or checked != boot + model_watch.CHECK10_S - 1
            or verify.get("ok") is not False or verify.get("alive") is not True
            or verify.get("missing") != [] or verify.get("differs") != [] or verify.get("book_problem")
            or (verify.get("timeouts") or {}).get("tool") != [0, 0]
            or any((verify.get("protected_tool_hashes") or {}).get(name) is not True for name in protected)):
        return None, None
    now = int(time.time())
    events = model_watch.kit_events() or []
    failure_kinds = sorted(
        kind for ts, kind in events if boot <= ts <= checked
        and kind in model_watch.DESK_FAILURES | model_watch.CLIENT_FAILURES
    )
    if failure_kinds != ["503", "503", "timeout", "timeout"] or model.get("failures_since_deploy") != 4:
        return None, None
    restored_boot = model_watch.model_health(events, now).get("kit_started_at")
    if (not restored_boot or restored_boot < rollback_at
            or now - restored_boot < model_watch.CHECK10_S or not model_watch.alive()):
        return None, None
    recent = price_notice_retry_calls(now, model_watch, events, restored_boot)
    if not recent["desk_failures"] * 5 < recent["calls"]:
        return None, None
    sample = model_watch.measure(rd(Path(meta, "wd.json"), {}))
    if sample["ts"] - restored_boot < model_watch.CHECK10_S:
        return None, None
    check = model_watch.check10(sample, dict(latest, restarted_at=restored_boot), deploys)
    if (check.get("ok") is not True or (check.get("model") or {}).get("kit_started_at") != restored_boot
            or any((check.get("protected_tool_hashes") or {}).get(name) is not True for name in protected)):
        return None, None
    return failed, dict(recovery, restored_check10_at=sample["ts"],
                        restored_kit_started_at=restored_boot, recent_model_calls=recent)


def fast_queue_recovery(entry, deploys, latest, meta=None):
    """Recognize an approved, exact incident after a healthy restored launch."""
    entry = entry or {}
    if entry.get("version") == "v1.105a":
        return price_notice_fast_recovery(entry, deploys, latest, MD if meta is None else meta)
    if entry.get("version") == "v1.109a":
        return forum_attribution_fast_recovery(entry, deploys, latest, MD if meta is None else meta)
    if (entry.get("version") != "v1.85" or entry.get("rollback_recovery") != SEALED_V185_RECOVERY
            or (limits.queue_owner_approval(entry, entry.get("tools", [])) or {}).get("kind") != limits.SEALED_SALES):
        return None, None
    recovery = SEALED_V185_RECOVERY
    check = latest.get("check10") or {}
    model = check.get("model") or {}
    if (latest.get("version") != recovery["restored_version"] or not check.get("ok")
            or (latest.get("check10_ok_at") or 0) <= recovery["rolled_back_at"]
            or (model.get("kit_started_at") or 0) <= recovery["rolled_back_at"]):
        return None, None
    failed = next((d for d in deploys if d.get("version") == recovery["rolled_back_version"]
                   and d.get("status") == "rolled_back" and d.get("rolled_back_at") == recovery["rolled_back_at"]), None)
    if not failed or failed.get("prev") != latest["version"]:
        return None, None
    incident = failed.get("check10") or {}
    metrics = incident.get("model") or {}
    judgment = incident.get("model_judgment") or {}
    if (incident.get("ok") is not False or incident.get("book_problem")
            or incident.get("tools_missing") or incident.get("direct_differs")
            or judgment.get("reasons") or judgment.get("desk_failures") != 1
            or metrics.get("failures_since_deploy") != 1 or metrics.get("http_403_since_deploy") != 0):
        return None, None
    return failed, dict(recovery, restored_check10_at=latest["check10_ok_at"],
                        restored_kit_started_at=model["kit_started_at"])


def verified_recovery_boot(latest, deploys):
    """Return the current boot only after a full successful check following the last restore."""
    restores = [d for d in deploys if d.get("status") == "rolled_back"
                and d.get("prev") == latest.get("version")
                and (d.get("rolled_back_at") or 0) >= scoring.deploy_started_at(latest)]
    if not restores:
        return None
    incident = max(restores, key=lambda d: d["rolled_back_at"])
    check = latest.get("recovery_check10") or latest.get("check10") or {}
    boot = (check.get("model") or {}).get("kit_started_at")
    if (not check.get("ok") or not boot or boot < incident["rolled_back_at"]
            or check.get("rollback_at", incident["rolled_back_at"]) != incident["rolled_back_at"]):
        return None

    import watchdog

    window_start = boot
    if check.get("provider_recheck_start"):
        events = watchdog.kit_events()
        recovered = watchdog.provider_recheck_start(events, boot, check.get("ts") or 0)
        if not recovered or check["provider_recheck_start"] != recovered:
            return None
        window_start = recovered
    if ((check.get("ts") or 0) < window_start + watchdog.CHECK10_S
            or check.get("model_check10_until") != window_start + watchdog.CHECK10_S):
        return None
    current = watchdog.model_health(watchdog.kit_events(), int(time.time()))
    return boot if current.get("kit_started_at") == boot and watchdog.alive() else None


def verified_layout_recheck(latest, verify, deploys):
    """Repeat the full check after an old process misclassified public detail tools."""
    if (verify.get("differs") != ["published or internal tool names differ"]
            or verify.get("missing") != [] or not verify.get("alive") or verify.get("book_problem")
            or latest.get("version") != "v1.278" or latest.get("meta_run") != "20261212-1230"):
        return False
    import watchdog
    check = latest.get("check10") or {}
    boot = (verify.get("model") or {}).get("kit_started_at")
    if (type(boot) is not int or boot != (check.get("model") or {}).get("kit_started_at")
            or check.get("model_check10_until") != boot + watchdog.CHECK10_S
            or check.get("ok") is not True or check.get("tools_missing") != [] or check.get("direct_differs") != []
            or check.get("managed_program_errors") != {} or check.get("book_problem")
            or not (boot + watchdog.CHECK10_S <= (verify.get("ts") or 0)
                    < (check.get("ts") or 0) == latest.get("check10_ok_at"))):
        return False
    for result in (verify, check):
        if any((result.get("protected_tool_hashes") or {}).get(tool) is not True
               for tool in ("restock","shop_desk","refund","refund_check","look","buy","forum")):
            return False
    try:
        book = json.loads(Path(AG, "data/book.jsonl").read_text().splitlines()[-1])
        sample = {"ts":int(time.time()), "alive":watchdog.alive(), "book_ts":book["ts"],
                  "tools_missing":sorted(set(watchdog.expected_tools()) - (watchdog.loaded_tools() or set()))}
        fresh = watchdog.check10(sample, latest, deploys)
        return (fresh.get("ok") is True and fresh.get("model_check10_until")==boot+watchdog.CHECK10_S
                and (fresh.get("model") or {}).get("kit_started_at")==boot)
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        return False


def fast_queue_errors(deploys, policy_changes, meta, *, entry=None):
    """Recheck watchdog health at dispatch and again under the live deploy lock."""
    latest = next((dep for dep in reversed(deploys) if dep.get("status") in ("watch", "kept")), {})
    started = scoring.deploy_started_at(latest)
    approved_incident, recovery = fast_queue_recovery(entry, deploys, latest, meta)
    recovered_boot = verified_recovery_boot(latest, deploys)
    if approved_incident and (entry or {}).get("version") == "v1.109a":
        started = recovery["restored_kit_started_at"]
    for dep in deploys + policy_changes:
        if dep is approved_incident:
            continue
        if (recovered_boot and dep in deploys and dep.get("status") == "rolled_back"
                and 0 < (dep.get("rolled_back_at") or 0) <= recovered_boot):
            continue
        rollback_at = dep.get("rolled_back_at") or scoring.deploy_started_at(dep)
        if (dep.get("status") in ("rolled_back", "trigger_no_snapshot", "rollback_pending", "aborted")
                and rollback_at >= started):
            return [f"fast queue stopped after failure or rollback of {dep['version']}"]
    run = latest.get("meta_run") or ""
    if re.fullmatch(r"\d{8}-\d{4}(?:\d{2}-\d+)?", run):
        verify_path = Path(meta, "agent", "runs", run, "verify.json")
        verify = rd(verify_path, {})
        if verify.get("ok") is False and not verify.get("pending"):
            from watchdog import CHECK10_S

            boot = (verify.get("model") or {}).get("kit_started_at")
            recorded_at = verify.get("ts")
            if recorded_at is None:
                try:
                    recorded_at = verify_path.stat().st_mtime
                except OSError:
                    pass
            check = latest.get("check10") or {}
            early = (type(boot) in (int, float) and boot > 0 and type(recorded_at) in (int, float)
                     and boot <= recorded_at < boot + CHECK10_S)
            current_passed = (early and check.get("ok") is True
                              and boot == (check.get("model") or {}).get("kit_started_at")
                              and (latest.get("check10_ok_at") or 0) >= boot + CHECK10_S)
            older_than_recovery = (recovered_boot and type(recorded_at) in (int, float)
                                   and recorded_at < recovered_boot)
            if not current_passed and not older_than_recovery and not verified_layout_recheck(latest,verify,deploys):
                return [f"fast queue stopped after a failed 10-minute check of {latest['version']}"]
    if latest and not (latest.get("check10_ok_at") or recovered_boot):
        return [f"{latest['version']} has not passed its 10-minute check yet"]
    def rechecked_362(dep):
        # Keep the failed desk check intact. Only this exact same-code Sol replay can resolve it.
        if dep.get("version") != "v1.362":
            return False
        replay = dep.get("model_364_recheck") or {}
        def digest(value):
            return sha(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())
        return (digest(dep.get("check10")) == "f6d2421ad1d8f92ee704f2e59add96471a6c6e7a5448563edc49c5610e8933cb"
                and digest(replay) == "71f0640835b2f3bc0b0036c2037efe86b51a1a831cb6e98e94d5aebb159c8e6c"
                and replay["check"]["ok"] is True)

    if any(dep.get("rollback_deferred_at") or dep.get("book_judgment_pending")
           or ((dep.get("check10") or {}).get("ok") is False and not rechecked_362(dep))
           for dep in deploys + policy_changes if dep.get("status") == "watch"):
        return ["fast queue stopped by a pending watchdog check or rollback"]
    return queue_watchdog_alert_errors(meta, fast_entry=entry, fast=True)


def queue_watchdog_alert_errors(meta, *, fast_entry=None, fast=False):
    """Keep alerts recorded. Admit a verified fast release only during healthy model activity."""
    records = rd(Path(meta, "wd.json"), {})
    alerts = set(records.get("health_alerts") or ())
    pin_alert = records.get("pin_alert")
    if not (alerts or pin_alert or records.get("timeout_alert_key")):
        return []
    reason = "fast queue stopped by an active watchdog alert" if fast else "queue stopped by an active watchdog alert"
    if not fast_entry or fast_entry.get("fast") is not True or pin_alert or alerts - {"desk_overload"}:
        return [reason]
    draft = rd(Path(meta, "agent", fast_entry.get("draft") or ""), None)
    if not automatic_queue_fix(fast_entry, draft):
        return [reason]

    import watchdog as model_watch

    now = int(time.time())
    events = model_watch.kit_events()
    if not events or not model_watch.alive():
        return [reason]
    boot = model_watch.model_health(events, now)["kit_started_at"]
    start = now - model_watch.CHECK10_S + 1
    if boot is None or any(start <= stamp <= now and kind in model_watch.CLIENT_FAILURES
                           for stamp, kind in events):
        return [reason]
    return [] if any(max(start, boot) <= stamp <= now
                     and (kind == "step" or isinstance(kind, model_watch.DeclaredSleep))
                     for stamp, kind in events) else [reason]


def automatic_queue_head(queue, live, deploys, now, read_draft):
    """Prefer the first error fix over a structural head when its draft and prerequisites are ready."""
    head = limits.queue_top(queue)
    goal_sha = sha(live.get("goal", "").encode("utf-8"))

    def eligible(entry):
        return (bool(entry and entry.get("draft"))
                and not limits.check_queue(entry, entry["version"], deploys, now)
                and not limits.check_version(entry["version"], deploys, queue.get("deny") or [], ())
                and goal_sha in (entry.get("bases") or [])
                and automatic_queue_fix(entry, read_draft(entry)))

    if limits.deployment_kind(head) == "structural_fix":
        first_error = next(
            (entry for entry in queue.get("entries", [])
             if entry.get("status", "queued") == "queued" and limits.deployment_kind(entry) == "error_fix"),
            None,
        )
        if eligible(first_error):
            return first_error
    return head if eligible(head) else None


def evaluation_class(entry, rebuild, before, after):
    changed = set(rebuild)
    changed.update(tool for tool in TRADE_TOOLS
                   if limits.numbered_section(before, tool) != limits.numbered_section(after, tool))
    if changed & TRADE_TOOLS:
        return "trade"
    if (limits.deployment_kind(entry) == "structural_fix" and entry.get("draft_by") == "orca"
            and changed <= STRUCTURAL_TOOLS):
        return "structural"
    return "standard"


def policy_evaluation_inputs(history, scope, *, fast, entry=None):
    """A forum-only policy watch need not delay a fast change to unrelated tools."""
    forum_tools = {"forum", "forum_post", "forum_watch", "card_writer", "policy"}
    tools = set(scope.get("tools", ()))
    if fast and entry and limits.queue_owner_approval(entry, entry.get("tools", [])):
        release = limits.HARNESS_RELEASES.get(entry.get("version"), {})
        tools.difference_update(release.get("presentation_only", ()))
    if not fast or not tools or tools & forum_tools:
        return history
    forum_limits = {"forum_cooldown_s", "forum_stock_cooldown_s", "forum_repeat_s",
                    "forum_food_min_s", "forum_stock_line_limit"}
    return [entry for entry in history
            if not (set((entry.get("audit") or {}).get("changes") or ())
                    and (entry.get("audit") or {})["changes"].keys() <= forum_limits)]


def evaluation_blockers(deploys, scope, now, *, automatic=False, check_scope=True):
    """Return watched releases that still bar a new deployment."""
    scoped = set(limits.evaluation_conflicts(deploys, scope)) if check_scope else set()
    for dep in deploys:
        if dep.get("status") != "watch":
            continue
        if dep.get("evaluation_class") == "structural":
            if (dep.get("check10_ok_at") and not dep.get("book_judgment_pending")
                    and not dep.get("rollback_deferred_at")
                    and now >= scoring.deploy_started_at(dep) + STRUCTURAL_OVERLAP_S):
                continue
        elif not (automatic or dep.get("evaluation_class") == "trade"
                  or TRADE_TOOLS.intersection(limits.eval_scope(dep)["tools"])
                  or dep["version"] in scoped):
            continue
        yield dep["version"]


def dropped_blocks(g0, g1):
    """{tool: {chars, logic, test}} for each verbatim block in g0 that g1 no longer carries, hashed the way
    watchdog.py's manifest check reads files (sha256 of the stripped text)."""
    out = {}
    for t in sorted(set(re.findall(r"\[(\w+) logic\.py", g0))):
        m0, m1 = re.search(BLOCK % (t, t), g0, re.S), re.search(BLOCK % (t, t), g1, re.S)
        if m0 and not m1:
            lg, ts = m0.group(2), m0.group(3)
            out[t] = {"chars": len(lg) + len(ts), "logic": sha(lg.strip().encode()), "test": sha(ts.strip().encode())}
    return out


def tmux(*a):
    subprocess.run(["tmux", *a], capture_output=True, cwd=HOME, check=a[0] == "new")


def queued_releases(deps):
    queue = rd(Path(MD, "agent", "queue.json"), {})
    limits.sync_queue(queue, deps)
    return queue


def release_approval(raw, entry, ver, rebuild):
    """Check recorded owner approvals without skipping any deploy rules."""
    if not entry or entry.get("version") != ver:
        return None
    approval = limits.queue_owner_approval(entry, rebuild)
    if not approval:
        return None
    try:
        queued = Path(MD, "agent", entry["draft"]).read_bytes()
        draft = json.loads(raw)
        if (draft == json.loads(queued) and limits.approval_matches(approval, draft, raw)
                and limits.approval_matches(approval, draft, queued)):
            return approval
    except (KeyError, OSError, ValueError):
        pass
    return None


def verify_forum_policy(source, root):
    check = Path(MD, "agent", "forum_policy.py")
    work = root / "forum-policy-test"
    work.mkdir()
    (work / "data").mkdir()
    policy_store.seed(work / "data" / "policy.json")
    cmd = jail.bwrap(ro=[str(source), str(check)], rw=[str(work)], cwd=str(work))
    result = subprocess.run(
        cmd + ["/usr/bin/python3", "-I", str(check), str(source / "logic.py")],
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, capture_output=True, text=True, timeout=25,
    )
    if result.returncode:
        detail = next((line for line in reversed(result.stderr.splitlines()) if line), "no test result")
        raise ValueError(f"forum_post offline policy test failed: {detail[:200]}")


def stage_sources(cur, new, patch, migration, rebuild, root, ver, by, policy_view=False, *, pins=None,
                  next_pins=None, approval=None, transition=False, policy_release=False):
    """Seal the source copy and the tool install before changing either live directory."""
    live = toolsource.read(Path(AG) / "toolsrc")
    sources = toolsource.read(migration) if migration else toolsource.candidate_sources(live, patch, new["goal"])
    before, after = cur["goal"], new["goal"]
    protected = toolsource.embedded_refunds(before)
    if (toolsource.MARKER not in after
            or (not transition and (sorted(toolsource.BLOCK_HEADERS.findall(after)) != sorted(protected)
                                    or toolsource.embedded_refunds(after) != protected))):
        raise ValueError("managed tools require an unchanged refund backup and no other embedded tool code")
    if not sources or set(sources) != set(toolsource.expected(after)):
        raise ValueError("toolsrc must contain exactly the tools named in the goal")
    if limits.dont_section(before) != limits.dont_section(after):
        raise ValueError("the [하지 않을 것] section changed")
    if migration:
        if live is not None or patch or by != "orca":
            raise ValueError("migration requires an explicit Orca deploy from a legacy goal")
        if set(sources) != set(toolsource.expected(before)):
            raise ValueError("migration cannot change the list of tools")
        for name, entry in sources.items():
            installed = Path(AG) / "tools" / name
            old_yml = (installed / "permission.yml").read_text(encoding="utf-8")
            rec = rd(installed / "forge.json", {})
            digest = {f: sha((installed / f).read_bytes()) for f in FILES}
            without_description = lambda text: re.sub(r"(?m)^description: .*?$", "", text)
            if (rec.get("sha256") != digest or rec.get("version") != entry["version"]
                    or without_description(old_yml) != without_description(entry["permission_yml"])):
                raise ValueError(f"{name}: existing kit record or permissions differ")
            block = re.search(BLOCK % (name, name), before, re.S)
            for i, (kind, filename) in enumerate(toolsource.CODE_FILES.items(), 2):
                original = entry[kind].encode("utf-8")
                if (installed / filename).read_bytes() != original or (block and block[i].encode() != original):
                    raise ValueError(f"{name}: {filename} differs from the original")
        changed = set(sources)
    else:
        if not live:
            raise ValueError("active toolsrc is missing")
        violations = limits.check_content(
            cur, dict(new, **{toolsource.PATCH: patch}),
            by == "meta-agent" and not (transition or toolsource.refund_archive_approved(approval)
                                        or (approval or {}).get("kind") in
                                        (limits.SEALED_SALES, limits.AUTONOMY_APPROVAL, limits.HARNESS_APPROVAL)),
            live, pins=pins, next_pins=next_pins, approval=approval, policy_release=policy_release,
        )
        if violations:
            raise ValueError("; ".join(message for _, message in violations))
        if toolsource.refund_archive_approved(approval):
            sources = toolsource.archive_permissions(sources)
        changed = {name for name, entry in sources.items() if entry != live.get(name)}
    if pins is not None:
        invalid = limits.check_refund_installation(pins, Path(AG) / 'tools')
        if invalid:
            raise ValueError('; '.join(message for _, message in invalid))
    elif transition or toolsource.refund_archive_approved(approval):
        raise ValueError("protected refund manifest hashes are missing")
    if policy_view:
        if by != "orca" or migration or "policy" not in changed or "policy" not in rebuild:
            raise ValueError("the policy view grant requires a direct Orca rebuild of changed policy code")
        entry = sources["policy"]
        old = "  write: [data/policy.json, data/policy_log.jsonl]\n"
        new = "  write: [data/policy.json, data/policy_log.jsonl, data/policy_view.json]\n"
        if entry["permission_yml"].count(old) != 1:
            raise ValueError("the policy write grant differs from the expected grant")
        sources["policy"] = dict(entry, permission_yml=entry["permission_yml"].replace(old, new))
    if not migration and limits.numbered_section(before, "forum_post") != limits.numbered_section(after, "forum_post"):
        if "forum_post" not in changed:
            verify_forum_policy(Path(AG) / "toolsrc" / "forum_post", Path(root))
    if migration:
        rebuild = sorted(sources)
    if changed - set(rebuild) or set(rebuild) - sources.keys():
        raise ValueError("every changed tool must be listed for direct installation")
    if len(rebuild) != len(set(rebuild)):
        raise ValueError("the rebuild list repeats a tool")
    needed = set(rebuild)
    autonomous = toolsource.AUTONOMY_MARKER in before and toolsource.AUTONOMY_MARKER in after
    parse = autonomy.parser(Path(KIT) / "forge_runner.py") if autonomous else None
    if toolsource.ANALYSIS_FORGE in before:
        _, findings = autonomy.audit(Path(AG), live, Path(KIT) / "forge_runner.py", analysis_forge=True,
                                     required=toolsource.expected(before))
        if findings:
            raise ValueError("active tool audit: " + "; ".join(findings))
    for name in sources.keys() - needed:
        folder = toolsource.installed(Path(AG) / "tools", name)
        valid = (autonomy.verified(folder, sources[name], parse) if autonomous
                 else toolsource.verify(folder, sources[name]))
        if not valid:
            raise ValueError(f"{name}: installed tool differs from toolsrc")

    if (approval or {}).get("kind") == limits.AUTONOMY_APPROVAL:
        plan = sources["plan"]
        permission = re.sub(
            r"(?m)^description: .*$",
            "description: 공급 시각·창 상태, 필수 작업(due), 순위·현금과 24시간 경쟁 비교를 보여 준다.",
            plan["permission_yml"], count=1,
        )
        sources["plan"] = dict(plan, permission_yml=permission)
    toolsource.write(Path(root) / "toolsrc", sources)
    direct = {}
    ctx = shop_ctx() if needed else None
    sys.path.insert(0, KIT)
    from forge_runner import parse_permission

    for name in sorted(needed):
        source = sources[name]
        kit_meta = parse_permission(source["permission_yml"])
        if kit_meta.get("name") != name or kit_meta.get("version") != source["version"]:
            raise ValueError(f"{name}: tool identity or version differs from metadata")
        perm = kit_meta.get("permission") or {}
        bad = forge_errors(name, dict(source, perm=perm))
        if bad:
            raise ValueError(f"{name}: {'; '.join(bad)}")
        folder = Path(root) / name
        folder.mkdir()
        payload = toolsource.payload(source)
        historical_trade_approval = (approval or {}).get("message") == "owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘"
        response_trade_approval = (name == "shop_desk" and ver in limits.DESK_RESPONSE_RELEASES
                                   and limits.desk_match_approved(approval))
        if name in ("restock", "shop_desk") and (historical_trade_approval or response_trade_approval):
            manifest = rd(Path(MD, "pinned", "manifest.json"), {})
            approved = (manifest.get(name) or {}).get("owner_releases", {}).get(ver, {})
            if toolsource.payload_hashes(source) != approved.get("files"):
                raise ValueError(f"{name}: files differ from the owner-approved manifest for {ver}")
        for filename, data in payload.items():
            (folder / filename).write_bytes(data)
        if name == "forum_post" and not migration:
            verify_forum_policy(folder, Path(root))
        if migration and name in ("inventory_sync", "book_check"):
            # These pre-existing tests use live inventory and write to data/.
            # The kit seal and unchanged bytes were verified above.
            result = "existing authenticated kit seal"
        else:
            test_root = Path(root) / "tests" / name
            if name == "stats":
                test_root = stats_live_copy(test_root)
                if toolsource.STANDING_ORDER in after:
                    standing_writes = set(toolsource.STANDING_WRITES)
                    if toolsource.PRICE_COVERAGE in after:
                        standing_writes.update(toolsource.PRICE_WRITES)
                    if (perm.get("wallet") != ["pay"] or perm.get("identity") != ["shop"]
                            or set(perm.get("write", [])) != standing_writes
                            or perm.get("exec") or perm.get("handles")):
                        raise ValueError("stats grants must match the approved standing buy dispatcher")
                elif any(perm.get(grant) for grant in ("write", "network", "wallet", "identity", "exec", "handles")):
                    raise ValueError("stats may only read the copied shop and market records")
            else:
                (test_root / "data").mkdir(parents=True)
                policy_store.seed(test_root / "data" / "policy.json")
            out = kit_test(str(folder), {} if name == "stats" else perm, ctx, str(test_root))
            if not out.get("ok"):
                raise ValueError(f"{name}: kit test failed: {str(out.get('error'))[:300]}")
            result = "passed"
        live_sample = look_live_data_test(folder, Path(root, "tests", "look-live-data"), ctx) if name == "look" else None
        if name == "restock" and ver == "v1.121":
            live_sample = order_live_data_test(folder, Path(root, "tests", "order-live-data"), ctx)
        record = {
            "tool": name,
            "version": source["version"],
            "forged_at": int(time.time()),
            "kit": ctx["kit"],
            "sha256": {filename: sha(data) for filename, data in payload.items()},
            "direct": ver,
        }
        (folder / "forge.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        if not toolsource.verify(folder, source):
            raise RuntimeError(f"{name}: staged files differ from toolsrc")
        direct[name] = {
            "tool_version": source["version"],
            "test_run": result,
            **({"live_data_dry_run": live_sample} if live_sample is not None else {}),
            **({"live_data_dry_run": out["result"]} if name == "stats" else {}),
            "logic": record["sha256"]["logic.py"],
            "test": record["sha256"]["test.py"],
            "same": True,
        }
    verify_pricing = toolsource.PRICE_COVERAGE in after
    buy_rebuilds = needed & ({"buy", "restock", "price_rule"} if verify_pricing else {"buy", "restock"})
    if buy_rebuilds:
        sample = buy_deploy_check.run_check(
            Path(AG), Path(__file__).resolve().parent / "agent", Path(root), Path(root, "tests", "buy-kit-run"),
            PY, str(Path(KIT, "forge_runner.py")), MARK, verify_pricing=verify_pricing,
            verify_trial="[품절 시험]" in after,
        )
        for name in buy_rebuilds:
            direct[name]["buy_kit_run_check"] = sample
    return direct, sources


def official_launcher(text):
    """Require the first startup exec to call the stock kit's run subcommand."""
    entry = next((line for line in text.splitlines() if line.lstrip().startswith("exec ")), "")
    return bool(re.match(r"\s*exec\s+\S*python(?:3)?\s+\S*/market-kit/agent_kit\.py\s+run(?:\s|$)", entry))


def main():
    check = "--check" in sys.argv
    hold = 0
    retry = "--retry-rolled-back" in sys.argv
    policy_view = "--policy-view" in sys.argv
    merge_playbook = "--merge-playbook" in sys.argv
    a = [x for x in sys.argv[1:] if x not in (
        "--check", "--retry-rolled-back", "--policy-view", "--merge-playbook"
    )]
    for flag in ("--hold", "--eval"):
        if flag in a:
            i = a.index(flag)
            hold = float(a[i + 1])
            del a[i : i + 2]
    limit_exc = hold_exc = approved = None
    if "--limit-exception" in a:
        i = a.index("--limit-exception")
        limit_exc = a[i + 1]
        del a[i : i + 2]
    if "--hold-exception" in a:
        i = a.index("--hold-exception")
        hold_exc = a[i + 1]
        del a[i : i + 2]
    if "--approved" in a:
        i = a.index("--approved")
        approved = a[i + 1]
        del a[i : i + 2]
    by = "external"
    if "--by" in a:
        i = a.index("--by")
        by = a[i + 1]
        del a[i : i + 2]
    migration = decision_check = not_before = meta_decision = None
    for flag in ("--migrate-toolsrc", "--decision-check", "--not-before", "--meta-decision"):
        if flag in a:
            i = a.index(flag)
            if flag == "--migrate-toolsrc":
                migration = a[i + 1]
            elif flag == "--decision-check":
                decision_check = json.loads(a[i + 1])
            elif flag == "--meta-decision":
                meta_decision = json.loads(a[i + 1])
            else:
                not_before = float(a[i + 1])
            del a[i : i + 2]
    ver, path, rebuild = a[0], a[1], a[2:]
    deps = rd(MD + "/deploys.json", [])
    cur = json.load(open(AG + "/agent.json"))
    raw = Path(path).read_bytes()
    draft = json.loads(raw)
    new = dict(draft)
    patch = new.pop(toolsource.PATCH, {})
    managed = bool(migration or patch or toolsource.MARKER in cur["goal"] or toolsource.MARKER in new["goal"])
    sources = None
    queue = queued_releases(deps)
    automatic = bool(meta_decision and meta_decision.get("automatic_queue"))
    head = (
        automatic_queue_head(queue, cur, deps, time.time(),
                             lambda row: rd(Path(MD, "agent", row["draft"]), None))
        if automatic else limits.queue_top(queue)
    )
    entry = next((e for e in queue.get("entries", []) if e.get("version") == ver
                  and e.get("status", "queued") == "queued"), None)
    exact_queue_release = False
    if entry and (limits.deployment_kind(entry) in limits.FIX_KINDS or "owner_approval" in entry):
        queued_draft = rd(Path(MD, "agent", entry.get("draft") or ""), None)
        if draft != queued_draft or sorted(rebuild) != sorted(entry.get("tools") or []):
            entry = dict(entry, error_fix=False, structural_fix=False)
        else:
            exact_queue_release = True
    policy_release = exact_queue_release and limits.policy_release(entry, cur["goal"], new["goal"], rebuild)
    eval_class = evaluation_class(entry if exact_queue_release else None, rebuild, cur["goal"], new["goal"])
    approval = release_approval(raw, entry, ver, rebuild)
    fast = (automatic and exact_queue_release and head == entry and entry.get("fast") is True
            and ("owner_approval" not in entry or approval is not None))
    rice_c_release = (approval or {}).get("kind") == limits.RICE_C_GRADE_APPROVAL
    goods_c_cost_release = (approval or {}).get("kind") == limits.GOODS_C_COST_APPROVAL
    raise_rice_c_cap = (ver == "v1.128" and (approval or {}).get("kind") == limits.HARNESS_APPROVAL
                        and approval.get("message") == "msg_5622108563b7")
    manifest = rd(MD + "/pinned/manifest.json", {})
    pins = toolsource.refund_pins(manifest, deps)
    next_pins = toolsource.refund_pins(manifest, deps, approval)
    pins = pins if any(pins.values()) else None
    transition = toolsource.is_refund_transition(cur["goal"], new["goal"])
    approval_errors = []
    if (approval or {}).get("kind") == limits.SEALED_SALES and not (automatic and by == "meta-agent"):
        approval_errors.append("sealed sales releases must use the automatic meta queue")
    if (approval or {}).get("kind") == limits.AUTONOMY_APPROVAL and not (automatic and by == "meta-agent"):
        approval_errors.append("shop autonomy must use the automatic meta queue")
    if ver in limits.MISS_RESTOCK_RELEASES:
        if not (automatic and by == "meta-agent" and fast
                and (approval or {}).get("kind") == limits.MISS_RESTOCK_APPROVAL):
            approval_errors.append("miss releases require their exact approval and automatic fast queue")
        approval_errors.extend(message for _, message in limits.check_version(ver, deps, (), ()))
        if retry:
            approval_errors.append("a miss release approval cannot be used again")
    if goods_c_cost_release and not (by == "meta-agent" and meta_decision and meta_decision.get("queue")):
        approval_errors.append("the queued goods C cost release must be deployed by the meta agent")
    if ver == "v1.128" and not (raise_rice_c_cap and fast and by == "meta-agent"):
        approval_errors.append("the raised rice C cap requires exact owner approval and the fast meta queue")
    if rice_c_release and by != "meta-agent":
        approval_errors.append("the queued rice C-grade release must be deployed by the meta agent")
    if automatic:
        if not exact_queue_release or not automatic_queue_fix(entry, draft):
            approval_errors.append("automatic deploy requires an exact queued Orca fix or fast owner-approved release")
        approval_errors.extend(message for _, message in limits.check_queue(head, ver, deps, time.time()))
    if policy_release:
        approval_errors.extend(message for _, message in limits.check_queue(head, ver, deps, time.time()))
    if policy_store.MARKER in cur["goal"] or toolsource.CONSOLIDATED in cur["goal"] or policy_release:
        try:
            active_policy = policy_store.read_policy(Path(AG, "data", "policy.json"))
            values = active_policy.get("thresholds")
            if rice_c_release or toolsource.CONSOLIDATED in cur["goal"]:
                approval_errors.extend(policy_ranges.food_c_cap_errors(active_policy))
            if values is not None or toolsource.CONSOLIDATED in cur["goal"] or policy_store.MARKER in cur["goal"]:
                approval_errors.extend(policy_ranges.errors(values))
        except (OSError, ValueError, AttributeError) as exc:
            approval_errors.append(f"cannot read policy.json: {exc}")
    if (managed and not migration and not pins and not toolsource.embedded_refunds(cur['goal'])
            and toolsource.FROZEN_REFUND_TOOLS.issubset(toolsource.expected(cur['goal']))):
        approval_errors.append('protected refund manifest hashes are missing')
    if transition:
        if (limits.deployment_kind(entry) != "structural_fix" or entry.get("draft_by") != "orca"
                or rebuild or patch):
            approval_errors.append("refund block removal requires the exact queued structural fix")
        approval_errors.extend(message for _, message in limits.check_queue(head, ver, deps, time.time()))
    incident_base = (entry or {}).get("incident_base_sources_sha256")
    if incident_base and incident_base != limits.sealed_digest(toolsource.read(Path(AG, "toolsrc"))):
        approval_errors.append("the incident draft needs a fresh replay on the current tool sources")
    if entry and "owner_approval" in entry:
        if not approval:
            approval_errors.append("the queued draft does not match its recorded owner approval")
        else:
            approval_errors.extend(message for _, message in limits.check_queue(head, ver, deps, time.time()))
    tmp = tempfile.mkdtemp(prefix=".direct-stage-", dir=MD)
    try:
        if approval_errors:
            direct, rest, errs = {}, [], approval_errors
        elif managed:
            direct, rest, errs = {}, [], []
            try:
                direct, sources = stage_sources(
                    cur, new, patch, migration, rebuild, tmp, ver, by, policy_view,
                    pins=pins, next_pins=next_pins, approval=approval, transition=transition, policy_release=policy_release,
                )
                if migration:
                    rebuild = sorted(sources)
            except (TypeError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                errs.append(f"toolsrc: {exc}")
        elif {"buy", "restock"}.intersection(rebuild):
            direct, rest, errs = {}, [], ["buy and restock changes require managed source for the no-payment kit runner test"]
        elif limits.numbered_section(cur["goal"], "forum_post") != limits.numbered_section(new["goal"], "forum_post"):
            direct, rest, errs = {}, [], ["forum_post changes require managed source for the offline posting tests"]
        else:
            direct, rest, errs = stage(path, rebuild, tmp, ver)
        if (merge_playbook or policy_view) and (not managed or by != "orca"):
            errs.append("the playbook merge and policy view require a managed Orca deploy")
        now = time.time()
        errs = guard(cur, new, deps, now, ver, limit_exc, approved, migrated=bool(migration and sources), transition=transition) + errs
        errs += [message for _, message in limits.check_queue_gap(entry, deps, now, fast=fast)]
        policy_changes = policy_store.history(MD)
        scope = meta_decision["scope"] if meta_decision is not None else {"tools": rebuild}
        policy = limits.deployment_policy(entry, deps + policy_changes, now)
        errs += [f"wait for evaluation of {version}"
                 for version in evaluation_blockers(
                     policy_evaluation_inputs(policy_changes, scope, fast=fast, entry=entry), scope, now,
                     automatic=automatic)]
        recovery_evidence = None
        if fast:
            errs += fast_queue_errors(deps, policy_changes, MD, entry=entry)
            latest = next((d for d in reversed(deps) if d.get("status") in ("watch", "kept")), {})
            _, recovery_evidence = fast_queue_recovery(entry, deps, latest, MD)
        else:
            errs += [f"wait for evaluation of {version}"
                     for version in evaluation_blockers(
                         deps, scope, now, automatic=automatic, check_scope=meta_decision is not None)]
            if entry and limits.deployment_kind(entry) == "strategy":
                errs += queue_watchdog_alert_errors(MD)
        if any(dep.get("status") in ("pending", "rollback_pending") for dep in policy_changes):
            errs.append("policy journal recovery is pending")
        errs += [message for _, message in limits.check_strategy_cap(policy)]
        if not official_launcher(Path(HOME, "run.sh").read_text(encoding="utf-8")):
            errs.append("run.sh must start the stock market-kit/agent_kit.py run")
        if not_before is not None and now < not_before:
            errs.append(f"deployment is waiting until {time.strftime('%F %T', time.localtime(not_before))}")
        prior = next((d for d in reversed(deps) if d.get("version") == ver), None)
        version_file = Path(HOME, f"agent.{ver}.json")
        if retry:
            if (by != "orca" or not managed or not prior or prior.get("status") != "rolled_back"
                    or rd(version_file, None) != new or hold != 6):
                errs.append("retry requires an identical rolled-back Orca release and --eval 6")
        elif managed and prior:
            errs.append(f"{ver} already exists")
        if decision_check and not scoring.valid_deploy_check(decision_check):
            errs.append("invalid decision check")
        bad = exc_errs("hold", hold_exc, ver, approved, deps)
        errs += bad
        skip_hold = hold_exc is not None and not bad
        if not skip_hold:
            errs += watch_errs(deps, now)
        if meta_decision is not None:
            active = next((d for d in reversed(deps) if d.get("status") in ("watch", "kept")), {})
            if (by != "meta-agent"
                    or meta_decision["base"] != [active.get("version"), scoring.deploy_started_at(active)]
                    or meta_decision["goal_sha"] != sha(cur["goal"].encode("utf-8"))):
                errs.append("the live agent changed since the meta decision")
            if meta_decision.get("queue"):
                errs += [message for _, message in limits.check_queue(head, ver, deps, now)]
            if Path(MD, "agent", "STOP").exists() or not Path(MD, "agent", "LIVE").exists():
                errs.append("meta live mode was disabled")
        if hold and not 1 <= hold <= 6:
            errs.append(f"evaluation window {hold} h is outside 1 to 6 h")
        eval_h = hold or TRADE_WATCH_S / 3600
        if eval_class == "trade":
            eval_h = max(eval_h, TRADE_WATCH_S / 3600)
        dropped = {} if managed else dropped_blocks(cur.get("goal", ""), new.get("goal", ""))
        prev = next(
            (
                d["version"]
                for d in reversed(deps)
                if d.get("status") in ("watch", "kept")
            ),
            None,
        )
        print(
            json.dumps(
                {
                    "version": ver,
                    "prev": prev,
                    "by": by,
                    "rebuild": rebuild,
                    "direct": direct,
                    "no_block": rest,
                    "cash_drop_allow": clear_units(new.get("goal", ""), now)[1],
                    "eval_h": eval_h,
                    "evaluation_class": eval_class,
                    "blocks_dropped": sorted(dropped),
                    "deployment_policy": policy,
                    "errors": errs,
                },
                ensure_ascii=False,
            )
        )
        if not check:
            decision = {"event": "deployment_policy", "ts": int(now), "version": ver, "by": by,
                        "admitted": not errs, "automatic_queue": automatic, "deployment_policy": policy}
            with Path(MD, "agent", "decisions.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(decision, ensure_ascii=False) + "\n")
        if errs or check:
            sys.exit(1 if errs else 0)
        snap = f"{MD}/snap/{prev}"
        if prev and not os.path.isdir(snap):
            os.makedirs(snap)
            shutil.copy(AG + "/agent.json", snap + "/agent.json")
            shutil.copytree(AG + "/tools", snap + "/tools")
            if os.path.isdir(AG + "/toolsrc"):
                shutil.copytree(AG + "/toolsrc", snap + "/toolsrc")
        book = json.loads(open(AG + "/data/book.jsonl").readlines()[-1])
        old_goal = open(AG + "/agent.json", "rb").read()
        archived_forges = []
        if toolsource.ANALYSIS_FORGE in cur["goal"] and sources:
            from harness.forge_review import archive_candidates

            archived_forges = archive_candidates(Path(HOME), sources, direct)
        tmux("kill-session", "-t", "r4v1")
        t = time.strftime("%H%M")
        moved, installed, relocated = [], [], []
        source_swapped = False
        old_policy_values = None
        legacy_archive = None
        cleaning = toolsource.CLEAN_LAYOUT in new["goal"] and toolsource.CLEAN_LAYOUT not in cur["goal"]
        consolidated = toolsource.CONSOLIDATED in new["goal"]
        consolidating = consolidated and toolsource.CONSOLIDATED not in cur["goal"]
        tools_root = Path(AG, "tools")
        playbook = None
        goods_c_max_cost_initialized = False
        food_c_cap_initialized = False
        food_c_cap_backup = Path(snap, "food_c_cap_before.json")
        try:
            if cleaning:
                from harness.legacy_archive import move as archive_legacy

                legacy_archive = archive_legacy(Path(AG), Path(MD), Path(snap), moved)
            for folder in archived_forges:
                archive = Path(tempfile.mkdtemp(prefix=f"{folder.name}-{prev}-{t}-", dir=Path(HOME, "retired-tools")))
                destination = archive / folder.name
                folder.rename(destination)
                moved.append((folder, destination))
            if policy_release and policy_store.MARKER not in cur["goal"]:
                policy_store.initialize(Path(AG, "data", "policy.json"))
            for tool in rebuild:
                location = toolsource.installed(tools_root, tool)
                if location.is_dir():
                    dst = Path(tempfile.mkdtemp(prefix=f"{tool}-{prev}-{t}-", dir=Path(HOME, "retired-tools")), tool)
                    location.rename(dst)
                    moved.append((location, dst))
            if consolidated:
                (tools_root / ".internal").mkdir(exist_ok=True)
            for tool in direct:
                location = (tools_root / ".internal" / tool
                            if consolidated and tool in toolsource.INTERNAL_TOOLS else tools_root / tool)
                Path(tmp, tool).rename(location)
                installed.append(location)
            if consolidating:
                for tool in sorted(toolsource.INTERNAL_TOOLS - set(direct)):
                    source, destination = tools_root / tool, tools_root / ".internal" / tool
                    source.rename(destination)
                    relocated.append((source, destination))
                old_policy_values = policy_store.apply_consolidation(Path(AG, "data", "policy.json"))
                if prev:
                    policy_store.write(Path(snap, "consolidation_policy_before.json"), old_policy_values)

            if managed:
                if os.path.isdir(AG + "/toolsrc"):
                    os.rename(AG + "/toolsrc", tmp + "/old-toolsrc")
                os.rename(tmp + "/toolsrc", AG + "/toolsrc")
                source_swapped = True
                installed_sources = toolsource.read(AG + "/toolsrc")
                autonomous = (toolsource.AUTONOMY_MARKER in cur["goal"] and
                              toolsource.AUTONOMY_MARKER in new["goal"])
                parse = autonomy.parser(Path(KIT) / "forge_runner.py") if autonomous else None
                for tool, source in installed_sources.items():
                    folder = toolsource.installed(tools_root, tool)
                    valid = (autonomy.verified(folder, source, parse) if autonomous and tool not in direct
                             else toolsource.verify(folder, source))
                    if source != sources[tool] or not valid:
                        raise RuntimeError(f"{tool}: installed files differ from active toolsrc")
                if pins:
                    for tool, expected in next_pins.items():
                        if toolsource.folder_hashes(toolsource.installed(tools_root, tool)) != expected:
                            raise RuntimeError(f"{tool}: installed files differ from the approved refund manifest")
                for tool, rec in direct.items():
                    rec["copy"] = f"direct/{ver}-{t}/{tool}"
                    shutil.copytree(toolsource.installed(tools_root, tool), f"{MD}/{rec['copy']}")
                live_bytes = (json.dumps(new, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
                if not retry:
                    version_file.write_bytes(live_bytes)
                Path(AG + "/agent.json").write_bytes(live_bytes)
            else:
                shutil.copy(path, f"{HOME}/agent.{ver}.json")
                shutil.copy(path, AG + "/agent.json")
            for (
                tool,
                rec,
            ) in (
                ({} if managed else direct).items()
            ):  # read back what the shop will load, against the goal it will read
                v = verify(f"{AG}/tools/{tool}", AG + "/agent.json", tool)
                if not v["same"]:
                    raise RuntimeError(
                        f"{tool} in agent/tools is not the block of the installed goal"
                    )
                rec.update(
                    v, copy=f"direct/{ver}-{t}/{tool}"
                )  # watchdog.py puts the tool back from this copy
                shutil.copytree(f"{AG}/tools/{tool}", f"{MD}/{rec['copy']}")
            if merge_playbook:
                from playbook_cleanup import merge_playbook as apply_merge
                playbook = apply_merge(Path(AG) / "data/playbook.json")
            if rice_c_release:
                food_c_cap_initialized = policy_store.initialize_food_c_cap(Path(AG, "data", "policy.json"))
            if raise_rice_c_cap:
                policy_store.apply_food_c_cap(Path(AG, "data/policy.json"), food_c_cap_backup)
            if goods_c_cost_release:
                goods_c_max_cost_initialized = policy_store.initialize_goods_c_max_cost(
                    Path(AG, "data", "policy.json")
                )
            restarted_at = int(time.time())
            startup_retry.launch(HOME, MD, ver)
        except (
            Exception
        ) as e:  # undo what this run did and start the shop on the old goal
            bad = f"{MD}/snap/failed-{time.strftime('%m%d-%H%M')}-direct"
            for location in installed:
                if location.is_dir():
                    os.makedirs(bad, exist_ok=True)
                    shutil.move(location, Path(bad, location.name))
            for source, destination in reversed(relocated):
                destination.rename(source)
            if consolidating and (tools_root / ".internal").exists():
                (tools_root / ".internal").rmdir()
            if old_policy_values is not None:
                policy_store.undo_consolidation(Path(AG, "data", "policy.json"), old_policy_values)
            if source_swapped:
                os.makedirs(bad, exist_ok=True)
                shutil.move(AG + "/toolsrc", bad + "/toolsrc")
            if os.path.isdir(tmp + "/old-toolsrc"):
                os.rename(tmp + "/old-toolsrc", AG + "/toolsrc")
            for location, dst in reversed(moved):
                dst.rename(location)
            with open(AG + "/agent.json", "wb") as fh:
                fh.write(old_goal)
            if playbook and playbook.get("backup"):
                shutil.copy2(playbook["backup"], Path(AG) / "data/playbook.json")
            if food_c_cap_initialized:
                try:
                    policy_store.undo_food_c_cap_initialization(Path(AG, "data", "policy.json"))
                except (OSError, ValueError) as policy_error:
                    e.add_note(f"could not restore food_c_cap: {policy_error}")
            if raise_rice_c_cap and food_c_cap_backup.is_file():
                try:
                    policy_store.restore_food_c_cap(Path(AG, "data/policy.json"), policy_store.read(food_c_cap_backup))
                except (OSError, ValueError) as policy_error:
                    e.add_note(f"could not restore rice C cap: {policy_error}")
            if goods_c_max_cost_initialized:
                try:
                    policy_store.undo_goods_c_max_cost_initialization(Path(AG, "data", "policy.json"))
                except (OSError, ValueError) as policy_error:
                    e.add_note(f"could not restore goods_c_max_cost: {policy_error}")
            startup_retry.launch(HOME, MD, prev or "previously installed")
            with open(MD + "/alerts.jsonl", "a") as fh:
                fh.write(
                    json.dumps(
                        {
                            "ts": int(time.time()),
                            "deploy_aborted": ver,
                            "why": " ".join([f"{type(e).__name__}: {e}", *getattr(e, "__notes__", [])])[:300],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            print("deploy aborted and undone:", type(e).__name__, e)
            sys.exit(1)
        if dropped:  # the watchdog guards a tool without a block by its manifest hash
            mp = MD + "/pinned/manifest.json"
            try:
                man = rd(mp, {})
                os.makedirs(MD + "/pinned", exist_ok=True)
                if os.path.isfile(mp):
                    shutil.copy(mp, f"{mp}.bak-{ver}-{t}")
                man.update(dropped)
                json.dump(man, open(mp + ".tmp", "w"), ensure_ascii=False, indent=1)
                os.replace(mp + ".tmp", mp)
            except Exception as e:  # the shop must start again whatever happens here
                with open(MD + "/alerts.jsonl", "a") as fh:
                    fh.write(json.dumps({"ts": int(time.time()), "manifest_error": ver, "why": str(e)[:200]}) + "\n")
        stack_eval_h = scoring.stacked_eval_hours(deps, restarted_at, eval_h)
        deps.append(
            {
                "version": ver,
                "ts": int(now),
                "prev": prev,
                "rebuild": rebuild,
                "status": "watch",
                "value0": book["balance"] + (book.get("inventory_cost") or 0),
                "by": by,
                "watch_rules": 5,
                "restarted_at": restarted_at,
                "eval_h": stack_eval_h,
                "evaluation_class": eval_class,
                "deployment_policy": policy,
            }
        )
        if automatic:
            deps[-1]["automatic_queue"] = True
        if fast:
            deps[-1]["fast"] = True
        if recovery_evidence:
            deps[-1]["rollback_recovery"] = recovery_evidence
        if approval:
            deps[-1]["owner_approval"] = approval
        if playbook is not None:
            deps[-1]["playbook_merge"] = playbook
        if retry:
            deps[-1]["retry_of_ts"] = prior["ts"]
            deps[-1]["judgment_window"] = {
                "hours": 6, "starts_at": restarted_at, "at": restarted_at + 21600,
                "owner": "next meta cycle", "metrics": ["timeouts", "sales", "cash"],
            }
        if managed:
            deps[-1]["toolsrc"] = {"active": "agent/toolsrc", "previous_snapshot": f"snap/{prev}/toolsrc" if os.path.isdir(snap + "/toolsrc") else None}
        if decision_check:
            deps[-1]["check"] = decision_check
        if meta_decision is not None:
            deps[-1].update(scope=scope, meta_run=meta_decision["run"])
            if stack_eval_h > eval_h:
                deps[-1]["requested_eval_h"] = eval_h
        scoring.record_concurrent_deploys(deps)
        if dropped:
            deps[-1]["blocks_dropped"] = sorted(dropped)
        if transition:
            deps[-1]["goal_chars_removed"] = len(cur["goal"]) - len(new["goal"])
        if direct:
            deps[-1]["direct"] = direct
        if archived_forges:
            deps[-1]["retired_forges"] = sorted(folder.name for folder in archived_forges)
        if legacy_archive:
            deps[-1]["legacy_archive"] = legacy_archive
        if limit_exc is not None:
            deps[-1].update(limit_exception=True, limit_exception_why=approved)
        if hold_exc is not None:
            deps[-1].update(hold_exception=True, hold_exception_why=approved)
        cu, allow = clear_units(new.get("goal", ""), now)
        if cu:
            deps[-1].update(clear_units=cu, cash_drop_allow=allow)
        scoring.write_deploys(MD, deps)
        print("deployed", ver, time.strftime("%F %T"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # this run's own staging folder


if __name__ == "__main__":
    if "--check" in sys.argv:
        main()
    else:
        with scoring.deploy_lock(MD):
            main()
