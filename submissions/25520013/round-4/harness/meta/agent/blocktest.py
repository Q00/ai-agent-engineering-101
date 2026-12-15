#!/usr/bin/env python3
"""Runs the test of every verbatim tool block that a draft goal changes, with the kit's own forge_runner.py.

  python blocktest.py <live goal.txt> <new goal.txt> <work dir> [--tools <live tools dir>] [--runner <forge_runner.py>] [--all]

Prints one JSON object {tool: {ok, error, wrote, base_ok, base_wrote, pass}}. `pass` is the verdict cycle.py
uses: the new block's test passes and writes no file under data/ that the live block's test does not also write.
It writes only under <work dir>. cycle.py runs it inside the no-network jail (jail.py); the model may run it in
its own sandbox before it answers. The fake signer answers the kit's wallet calls the way the real kit does in a
test: nothing is signed with a real key and nothing is paid.
"""

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import limits  # noqa: E402


class Signer(BaseHTTPRequestHandler):
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["content-length"])))
        out = {
            "result": "0x" + "0" * 64 if req.get("op") == "pay" else "test-signature"
        }
        if not req.get("testing"):
            out = {"error": "blocktest signs nothing outside a test"}
        elif req.get("op") == "sign_jwt":
            claims = ({"alg": "EIP191", "typ": "JWT"}, req["payload"])
            encoded = [
                base64.urlsafe_b64encode(json.dumps(part, ensure_ascii=False).encode()).rstrip(b"=").decode()
                for part in claims
            ]
            out = {"result": ".".join([*encoded, "test-signature"])}
        b = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


def seed_stats_fixture(root):
    """Give the jailed stats test the shared code and a synthetic read-only ledger."""
    root = Path(root)
    sources = Path(__file__).resolve().parent
    destination = root.parent / "meta/agent"
    for name in ("harness/shop_stats.py", "harness/assortment.py", "sealed_ledger.py"):
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sources / name, target)
    path = destination / "cache/ledger_tail.jsonl"
    path.parent.mkdir(exist_ok=True)
    now = int(time.time())
    path.write_text("".join(json.dumps({"ts": stamp, "kind": "supply", "data": {}}) + chr(10)
                            for stamp in (now - 7 * 3600, now)))


def run_block(block, root, tool, perm_text, runner, port, policy=None):
    """Runs one block's test.py in its own shop root. Returns (ok, error, trace, files written under data/)."""
    td = f"{root}/tools/{tool}"
    os.makedirs(td, exist_ok=True)
    os.makedirs(root + "/data", exist_ok=True)
    if tool == "stats":
        seed_stats_fixture(root)
    policy_path = Path(root, "data", "policy.json")
    if policy:
        shutil.copyfile(policy, policy_path)
    open(td + "/logic.py", "w").write(block["logic"])
    open(td + "/test.py", "w").write(block["test"])
    open(td + "/permission.yml", "w").write(perm_text)
    req = {
        "args": {},
        "market": "https://market.ourolabs.ai",
        "name": "lee-sungsoo",
        "root": root,
        "shop_url": "https://<shop-public-url>:8443",
        "tokens": {"shop": "test-token"},
        "addresses": {"shop": "0x" + "1" * 40},
        "signer": f"http://127.0.0.1:{port}/",
        "cap": "c",
        "entities": ["shop"],
    }
    try:
        p = subprocess.run(
            [sys.executable, "-I", runner, td, "test"],
            input=json.dumps(req),
            capture_output=True,
            text=True,
            timeout=120,
            cwd=root,
        )
        line = [x for x in p.stdout.splitlines() if x.startswith("@@forge-result@@ ")]
        r = (
            json.loads(line[-1].split(" ", 1)[1])
            if line
            else {"ok": False, "error": p.stderr[-400:]}
        )
    except subprocess.TimeoutExpired:
        r = {"ok": False, "error": "test ran longer than 120 s"}
    written = sorted(os.listdir(root + "/data"))
    if policy and "policy.json" in written and policy_path.read_bytes() == Path(policy).read_bytes():
        written.remove("policy.json")
    return (
        bool(r.get("ok")),
        (r.get("error") or "")[:300],
        (r.get("trace") or "")[-400:],
        written,
    )


def main():
    a = sys.argv[1:]
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    live, new, work = open(a[0]).read(), open(a[1]).read(), os.path.abspath(a[2])
    tools_dir = opt("--tools", "")
    runner = opt("--runner", os.path.expanduser("~/r4-v1/market-kit/forge_runner.py"))
    old, blocks = limits.blocks(live), limits.blocks(new)
    if "--blocks" in a:
        with open(opt("--blocks", "")) as f:
            old, blocks = json.load(f)
    policy = opt("--policy", None)
    names = sorted(t for t in blocks if "--all" in a or blocks[t] != old.get(t))
    candidate_permissions = {}
    if "--candidate-permissions" in a:
        candidate_permissions = json.loads(Path(opt("--candidate-permissions", "")).read_text())
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Signer)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_port
    except OSError:  # a sandbox without sockets (the model's): tests that need no wallet call still run
        port = 9
        print("blocktest: no fake signer here, a test that signs or pays will fail", file=sys.stderr)
    out = {}
    for t in names:
        perm = f"{tools_dir}/{t}/permission.yml"
        perm_text = (
            open(perm).read()
            if tools_dir and os.path.exists(perm)
            else f"name: {t}\npermission:\n  network: []\n  write: []\n  timeout: 60\n"
        )
        ok, err, trace, wrote = run_block(
            blocks[t], f"{work}/new/{t}", t, candidate_permissions.get(t, perm_text), runner, port, policy
        )
        base_ok, base_wrote = None, []
        if t in old:
            base_ok, _, _, base_wrote = run_block(
                old[t], f"{work}/live/{t}", t, perm_text, runner, port, policy
            )
        if ok and t == "forum_post" and "--blocks" in a:
            policy_dir = f"{work}/forum-policy"
            os.makedirs(policy_dir, exist_ok=True)
            check = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forum_policy.py")
            if policy:
                Path(policy_dir, "data").mkdir(exist_ok=True)
                shutil.copyfile(policy, Path(policy_dir, "data", "policy.json"))
            try:
                verdict = subprocess.run(
                    [sys.executable, "-I", check, f"{work}/new/{t}/tools/{t}/logic.py"],
                    cwd=policy_dir, capture_output=True, text=True, timeout=25,
                )
                ok = verdict.returncode == 0
                if not ok:
                    err = "forum posting policy: " + (verdict.stderr.strip().splitlines() or ["no test result"])[-1][:200]
            except subprocess.TimeoutExpired:
                ok, err = False, "forum posting policy test timed out"
        extra = sorted(set(wrote) - set(base_wrote))
        out[t] = {
            "ok": ok,
            "error": err
            or (f"the test wrote new files under data/: {extra}" if extra else ""),
            "trace": trace,
            "wrote": wrote,
            "base_ok": base_ok,
            "base_wrote": base_wrote,
            "pass": ok and not extra,
        }
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
