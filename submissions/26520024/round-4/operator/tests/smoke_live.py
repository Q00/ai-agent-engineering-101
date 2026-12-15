"""Live smoke test on the real Claude account (no market needed). Run by hand:

    conda activate round4 && python tests/smoke_live.py

1. starts the gateway on a scratch agent dir, 2. asks it for a move with the kit's own Model class, system prompt and
context (the strategist writes the first brief on Opus, an executor moves on Haiku), 3. has the toolsmith (Opus) write
a tool and puts it through the kit's own forge_tool sandbox test.
"""
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "scripts" / "round4"))
sys.path.insert(0, str(HERE / "gateway"))
import agent_kit as K  # noqa: E402
import market_kit as mk  # noqa: E402
import team as T  # noqa: E402

DIRECTORY = {"entities": [{"id": e, "name": n, "card": f"https://market.ourolabs.ai/entities/{e}/.well-known/agent-card.json"}
                          for e, n in [("orders", "Order desk"), ("clearing", "Clearing house"),
                                       ("wholesale", "Wholesale market"), ("forum", "Forum"), ("board", "Scoreboard"),
                                       ("bank", "Maroo bank")]],
             "conventions": "Each entity has an Agent Card; GET /api/agents lists all agents."}


def main():
    work = Path(tempfile.mkdtemp(prefix="r4-smoke-"))
    agent_dir = work / "agent"
    agent_dir.mkdir()
    shutil.copy(HERE / "round-4" / "agent.json", agent_dir / "agent.json")
    (agent_dir / "logs").mkdir()
    key, port = secrets.token_hex(8), mk.free_port()
    env = dict(os.environ, R4_GATEWAY_KEY=key)
    gw = subprocess.Popen([sys.executable, str(HERE / "gateway" / "server.py"), "--agent-dir", str(agent_dir),
                           "--state", str(work / "state"), "--port", str(port)], env=env)
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        os.environ.update(AGENT_LLM_BASE=f"http://127.0.0.1:{port}/v1", AGENT_LLM_MODEL="claude-team",
                          AGENT_LLM_KEY=key)
        agent = json.loads((agent_dir / "agent.json").read_text())
        keys = {"shop": mk.load_key(agent_dir / "shop_wallet.key"), "buyer": mk.load_key(agent_dir / "buyer_wallet.key")}
        ctx = {"market": "https://market.ourolabs.ai", "name": "smoke", "tokens": {"shop": "x", "buyer": "x"},
               "addresses": {r: k.address for r, k in keys.items()}, "signer": K.Signer(keys, agent_dir),
               "shop_url": "https://example.trycloudflare.com"}
        tb = K.Toolbox(agent_dir, ctx)
        mind = K.Mind(agent_dir, agent, K.Model(agent), tb, ctx, ["shop", "buyer"])
        mind.directory = DIRECTORY
        messages = [{"role": "system", "content": f"{K.WORLD}\n\n{K.FORMAT}"}, {"role": "user", "content": mind.context([])}]

        t = time.time()
        raw = mind.model.complete(messages)
        move = K.parse(raw)
        print(f"\n[1] first move in {time.time() - t:.0f} s:", json.dumps(move, ensure_ascii=False)[:600])
        assert move and move["action"], "no move"

        team = T.Team(agent_dir, work / "state")
        t = time.time()
        tool = team.toolsmith({"action": "forge_tool", "args": {
            "name": "market_directory",
            "description": "Reads the market's directory card and every entity's Agent Card; no args.",
            "permission": {"network": ["market.ourolabs.ai"], "timeout": 60},
            "spec": "GET {kit.market}/.well-known/agent-card.json, then each entity's card URL from its 'entities' "
                    "list. Return {ok, entities: [{id, name, description, skills: [skill names]}], errors: [...]}. "
                    "A card that fails goes to errors; the tool never raises. The test must pass offline."}},
            messages[0]["content"], messages, time.time() + 160)
        print(f"\n[2] toolsmith wrote {tool['name']} in {time.time() - t:.0f} s; permission {tool.get('permission')}")
        out = tb.forge(tool)
        print("[3] kit forge_tool:", json.dumps(out, ensure_ascii=False)[:600])
        print("\nsubagent log:")
        for line in (agent_dir / "logs" / "subagents.jsonl").read_text().splitlines():
            e = json.loads(line)
            print(f"  {e.get('role'):10} {e.get('purpose'):14} {e.get('model', ''):18} ok={e.get('ok')} "
                  f"{e.get('ms', '')} ms {e.get('error', '')}")
        print("\nbrief:", json.dumps(team.brief(), ensure_ascii=False)[:800])
        return 0 if out.get("test") == "passed" else 1
    finally:
        gw.terminate()
        print(f"\nscratch dir: {work}")


if __name__ == "__main__":
    sys.exit(main())
