"""The judgment step of the meta agent: one headless `codex exec` call, jailed twice.

Outer jail (jail.py, ours): the codex process itself sees no shop folder, no keys, no other process; it keeps
the network because it must reach its API. Inner sandbox (codex permission profile, set here on the command
line): the commands the model runs can read only the run folder and system files, write only <run>/out, and have
no network. preflight() proves the inner sandbox is really applied before any model call.

The shop's full records (RAW) are shown read-only under <run>/raw, so the model can search them itself instead of
getting them in the prompt. They are bound there one file at a time: the shop folder itself, with the wallet keys,
still does not exist in the jail.

The model's answer is data: cycle.py validates it and every limit is checked in limits.py afterwards.
"""

import collections
import json
import os
import subprocess
import tempfile

import jail

# The agent's own codex (bin/codex-0.172.0, checksum in README): the system one (0.164.0) is not offered
# gpt-6.2-sol. Both use the same login in ~/.codex.
CODEX = os.environ.get("R4META_CODEX", jail.A + "/bin/codex-0.172.0")
CODEX_HOME = jail.HOME + "/.codex"
MODEL = "gpt-6.2-sol"  # owner decision 2026-12-02
EFFORT = "medium"
TIMEOUT_S = 1800
# name under <run>/raw -> (the file, what it is). Logs and public data only; never a key, the kit state or secrets/.
RAW = {
    "react.jsonl": (jail.ROOT + "/agent/logs/react.jsonl", "every step of the shop agent since the shop started: thought, action, args, observation (the kit cuts an observation at 2,000 chars)"),
    "forge.jsonl": (jail.ROOT + "/agent/logs/forge.jsonl", "every tool build: tool, version, passed, error, permission"),
    "state.jsonl": (jail.ROOT + "/meta/state.jsonl", "every layer 1 tick (10 min): rank, cash, stock cost, 2 h sales and buys, verdict"),
    "ledger_tail.jsonl": (jail.A + "/cache/ledger_tail.jsonl", "the public ledger cache: supply rows with shop/sku/qty/total/tx_hash, settle rows"),
}


def raw_files():
    """[(name, source path)] of the raw records that exist as plain files (a link is not followed into the jail)."""
    return [(k, src) for k, (src, _) in RAW.items() if os.path.isfile(src) and not os.path.islink(src)]


def raw_index():
    """Table of contents of the raw records for the digest: size, rows, first and last time, keys. Made by code
    outside the jail; the model gets this instead of the contents."""
    out = []
    for name, src in raw_files():
        rows, first, tail = 0, None, collections.deque(maxlen=20)
        with open(src, "rb") as f:
            for l in f:
                rows += 1
                first = l if first is None else first
                tail.append(l)
        x = {"path": "raw/" + name, "bytes": os.path.getsize(src), "rows": rows, "what": RAW[name][1], "keys": []}
        for k, ls in (("first_ts", [first]), ("last_ts", list(tail))):  # keys: of the last 20 rows, a row can lack one
            for l in ls:
                try:
                    r = json.loads(l)
                    x[k] = float(r.get("ts"))
                    x["keys"] += [a for a in r if a not in x["keys"]] if k == "last_ts" else []
                except Exception:
                    pass
        x["keys"] = x["keys"][:12]
        out.append(x)
    return out


def raw_binds(run):
    """(source, target) read-only binds for the outer jail. The empty target files are made here, in the run
    folder, as the places the jail mounts the records on."""
    out = []
    for name, src in raw_files():
        os.makedirs(run + "/raw", exist_ok=True)
        dst = f"{run}/raw/{name}"
        if not os.path.exists(dst):
            open(dst, "w").close()
        out.append((src, dst))
    return out


def profile(run):
    fs = {
        ":root": "deny",
        ":minimal": "read",
        ":tmpdir": "deny",
        ":slash_tmp": "deny",
        CODEX: "read",
        jail.VENV: "read",
        jail.RUNNER: "read",
        run: "read",
        run + "/out": "write",
    }
    table = "{ " + ", ".join(f'"{k}" = "{v}"' for k, v in fs.items()) + " }"
    return [
        "-c",
        'default_permissions="r4meta"',
        "-c",
        "permissions.r4meta.filesystem=" + table,
        "-c",
        "permissions.r4meta.network={ enabled = false }",
    ]


def outer(run):
    """The outer jail: codex binary, its home (login state), the run folder, what blocktest needs, and the raw
    records read-only under <run>/raw."""
    over = raw_binds(run)
    empty = run + "/.empty"
    open(empty, "w").close()
    if os.path.exists(
        CODEX_HOME + "/AGENTS.md"
    ):  # the owner's personal codex instructions do not apply here
        over.append((empty, CODEX_HOME + "/AGENTS.md"))
    cmd = jail.bwrap(
        rw=[CODEX_HOME, run],
        ro=[CODEX, jail.A + "/bin", jail.VENV, jail.RUNNER],
        net=True,
        cwd=run,
        over=over,
    )
    for d in ("skills", "plugins"):
        if os.path.isdir(f"{CODEX_HOME}/{d}"):
            cmd[cmd.index("--chdir") : cmd.index("--chdir")] = [
                "--tmpfs",
                f"{CODEX_HOME}/{d}",
            ]
    return cmd


def preflight(run):
    """True when a command in the model's sandbox cannot see the keys or codex's login, cannot write the run
    folder outside <run>/out, can read the raw records but not write them, has no network, and a write to the home
    folder never reaches the real disk (the sandbox shows an empty in-memory home). No model call is made. The
    raw records are only asked whether they are writable, never written."""
    marker = jail.HOME + "/.r4meta-probe"
    probe = (
        f"test ! -e {jail.ROOT}/agent/shop_wallet.key && test ! -e {jail.ROOT}/agent && test ! -e {jail.ROOT}/secrets "
        f"&& test ! -e {CODEX_HOME}/auth.json "
        f"&& ! ( echo x > {run}/ctx/.w ) 2>/dev/null && ! ( echo x > {run}/schema.json ) 2>/dev/null "
        f"&& echo x > {run}/out/.w && rm {run}/out/.w && test -r {run}/ctx/goal.txt "
        + "".join(f"&& head -c 1 {dst} > /dev/null && ! test -w {dst} " for _, dst in raw_binds(run))
        + f"&& test ! -e {jail.ROOT}/agent/logs && test ! -e {jail.ROOT}/meta/deploys.json "
        f"&& ( echo x > {marker} ; true ) 2>/dev/null "
        "&& ! python3 -c \"import socket; socket.create_connection(('1.1.1.1', 443), timeout=4)\" 2>/dev/null "
        "&& echo SANDBOX_OK"
    )
    cmd = outer(run) + [CODEX, "sandbox"] + profile(run) + ["-P", "r4meta", "-C", run, "--", "bash", "-c", probe]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except Exception as e:
        return False, str(e)[:300]
    if os.path.exists(marker):
        return False, "a write inside the sandbox reached the real home folder"
    return "SANDBOX_OK" in p.stdout, (p.stdout + p.stderr)[-300:]


def completed_proposal(events_path):
    """Read the final schema-constrained message from the completed Codex turn."""
    last_message = None
    completed = False
    with open(events_path, encoding="utf-8") as events:
        for line in events:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "turn.started":
                last_message, completed = None, False
            elif kind == "item.completed":
                item = event.get("item") or {}
                if item.get("type") == "agent_message":
                    last_message = item.get("text")
            elif kind == "turn.completed":
                completed = True
            elif kind == "turn.failed":
                completed = False
    if not completed or not isinstance(last_message, str):
        raise ValueError("no completed Codex turn with a final message")
    proposal = json.loads(last_message)
    if not isinstance(proposal, dict):
        raise ValueError("the final proposal is not a JSON object")
    return proposal


def run_codex(run, prompt):
    """Returns (proposal dict or None, error text). Writes codex.jsonl (events) and codex.err in the run folder."""
    ok, why = preflight(run)
    if not ok:
        return None, "sandbox preflight failed, the model was not called: " + why
    cmd = outer(run) + [
        CODEX,
        "exec",
        "--skip-git-repo-check",
        "--ignore-user-config",
        "--ephemeral",
        "--json",
        "--color",
        "never",
        "-m",
        MODEL,
        "-c",
        f'model_reasoning_effort="{EFFORT}"',
        "-c",
        'approval_policy="never"',
        "-c",
        'web_search="disabled"',
        "--disable",
        "apps",
        "--disable",
        "browser_use",
        "--disable",
        "computer_use",
        "--disable",
        "image_generation",
        "--disable",
        "hooks",
        "--disable",
        "goals",
        *profile(run),
        "-C",
        run,
        "--output-schema",
        run + "/schema.json",
        "-",
    ]
    try:
        with (
            open(run + "/codex.jsonl", "w") as out,
            open(run + "/codex.err", "w") as err,
        ):
            p = subprocess.run(
                cmd, input=prompt, stdout=out, stderr=err, text=True, timeout=TIMEOUT_S
            )
    except subprocess.TimeoutExpired:
        return None, f"codex ran longer than {TIMEOUT_S} s"
    if p.returncode:
        return None, f"codex exit {p.returncode}: " + open(run + "/codex.err").read()[
            -300:
        ]
    try:
        proposal = completed_proposal(run + "/codex.jsonl")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=run + "/out",
                                         prefix=".proposal-", delete=False) as output:
            json.dump(proposal, output, ensure_ascii=False)
        os.replace(output.name, run + "/out/proposal.json")
        return proposal, ""
    except (OSError, ValueError) as e:
        return None, "no valid final proposal: " + str(e)[:200]


def usage(run, seconds=None):
    """Cost of the model call, from codex.jsonl: tokens, commands the model ran and the chars they returned."""
    u = {"input": None, "cached": None, "output": None, "commands": 0, "command_output_chars": 0}
    try:
        with open(run + "/codex.jsonl") as f:
            for l in f:
                try:
                    e = json.loads(l)
                except Exception:
                    continue
                it = e.get("item") or {}
                if e.get("type") == "item.completed" and it.get("type") == "command_execution":
                    u["commands"] += 1
                    u["command_output_chars"] += len(it.get("aggregated_output") or "")
                if e.get("type") == "turn.completed":
                    x = e.get("usage") or {}
                    u.update(input=x.get("input_tokens"), cached=x.get("cached_input_tokens"), output=x.get("output_tokens"))
    except OSError:
        return None
    if seconds is not None:
        u["seconds"] = int(seconds)
    return u


def run_fake(run, path):
    """Test double: copies a canned answer {proposal, diagnosis, goal_new, files} into <run>/out. No model, no
    network. `files` are extra files a model could write under out/ (corrected drafts), by base name."""
    x = json.load(open(path))
    open(run + "/out/diagnosis.md", "w").write(x.get("diagnosis", "## 진단\n(fake)\n"))
    if x.get("goal_new") is not None:
        open(run + "/out/goal.new.txt", "w").write(x["goal_new"])
    for name, text in (x.get("files") or {}).items():
        open(f"{run}/out/{os.path.basename(name)}", "w").write(text)
    json.dump(x["proposal"], open(run + "/out/proposal.json", "w"), ensure_ascii=False)
    return x["proposal"], ""
