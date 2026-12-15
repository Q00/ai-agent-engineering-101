#!/usr/bin/env python3
"""For the model, before it answers: checks a goal draft against the content limits and runs the changed tool tests.

  python3 kit/precheck.py [ctx dir=ctx] [new goal=out/goal.new.txt] [work dir=out/precheck] [--as-queue]

Prints the violations cycle.py would find in the goal text (as a model-written goal) and the test result of each
changed verbatim block. With --as-queue the tool sources come from the named draft's sibling directory,
and the same model-authored limits used by the draft op apply. A queue precheck fails if the changed tool tests
cannot run or do not all pass. Cycle.py checks the draft again after the answer and applies the deployment gates.
"""

import json
import os
import subprocess
import sys

K = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, K)
import limits  # noqa: E402
import toolsource  # noqa: E402

as_queue = "--as-queue" in sys.argv[1:]
a = [x for x in sys.argv[1:] if x != "--as-queue"]
ctx = a[0] if a else "ctx"
new = a[1] if len(a) > 1 else "out/goal.new.txt"
work = a[2] if len(a) > 2 else "out/precheck"
live = json.load(open(ctx + "/agent_fields.json"))
live["goal"] = open(ctx + "/goal.txt").read()
goal = open(new).read() if os.path.isfile(new) else live["goal"]
sources = toolsource.read(ctx + "/toolsrc")
patch_dir = new.removesuffix(".goal.txt") + ".toolsrc" if as_queue else "out/toolsrc"
patch = toolsource.read_draft(patch_dir, sources)
draft = dict(live, goal=goal, **({toolsource.PATCH: patch} if patch else {}))
v = limits.check_content(live, draft, True, sources)
if v:
    print("violations:", json.dumps(v, ensure_ascii=False, indent=2))
    sys.exit(1)
blocks_opt = []
if sources is not None:
    pair = (toolsource.block_map(sources), toolsource.block_map(toolsource.apply(sources, patch)))
    os.makedirs(work, exist_ok=True)
    pair_path = work + "/blocks.json"
    with open(pair_path, "w") as f:
        json.dump(pair, f, ensure_ascii=False)
    blocks_opt = ["--blocks", pair_path]
    changed = sorted(t for t in pair[1] if pair[0][t] != pair[1][t])
else:
    changed = limits.changed_tools(live["goal"], goal)
new = new if os.path.isfile(new) else ctx + "/goal.txt"
print(
    "goal chars:", len(goal), " changed chars:", limits.delta_chars(live["goal"], goal)
)
print("changed tools:", changed)
print("checked as:", "queue draft" if as_queue else "goal for deploy_new")
print("violations:", json.dumps(v, ensure_ascii=False, indent=1) if v else "none")
try:
    env = json.load(open(K + "/env.json"))  # written by cycle.py: the shop's python (it has httpx) and the runner
except Exception:
    env = {}
py = env.get("python") if os.path.exists(str(env.get("python"))) else sys.executable
try:
    p = subprocess.run(
        [
            py,
            "-I",
            K + "/blocktest.py",
            ctx + "/goal.txt",
            new,
            work,
            "--tools",
            ctx + "/tools",
        ]
        + blocks_opt + (["--runner", env["runner"]] if env.get("runner") else []),
        capture_output=True,
        text=True,
        timeout=600,
    )
    print("block tests:", p.stdout.strip()[-3000:] or p.stderr[-600:])
    if as_queue:
        results = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {}
        sys.exit(0 if p.returncode == 0 and set(results) == set(changed)
                 and all(result.get("pass") for result in results.values()) else 1)
    print(
        "note: a test that asks the test signer for a signature (shop_desk) cannot pass in this sandbox (no sockets); "
        "the program runs every draft's tests again in its own jail after the answer."
    )
except Exception as e:
    print("block tests could not run here:", str(e)[:200])
    if as_queue:
        sys.exit(1)
