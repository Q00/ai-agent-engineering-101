#!/usr/bin/env python3
"""Restart only the OpenAI relay (openai_shim.py, 127.0.0.1:9010) when it is down while the kit is running.
System crontab, every 5 min (the person 12-13 00:1x: "vscode 잘 다운 되니깐 서버에서 잘 돌아가도록 하고 있어 확인 한 번 해줘").

Why: harness/meta_harness.py restarts the kit when the supervisor is down or its log goes silent, but a dead relay leaves
the kit running and logging "model call failed" every few seconds, so nothing restarts it and the agent stops buying
(the same picture as the 12-12 credit outage). A full run.sh restart would bring the relay back but also rebuild the
Cloudflare tunnel (429s on 12-06), so this restarts the relay alone with the token the running kit already holds
(AGENT_LLM_KEY in the kit's environment), the key and settings from .kit/llm.env, and nothing printed.

    relay_keepalive.py                     # check, restart if needed
    relay_keepalive.py --dry --port 9999   # test: report what it would do on a port nobody listens on
"""
import os, socket, subprocess, sys, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.expanduser("~/Desktop/han/agent-market")
PY = os.path.join(STATE, ".venv", "bin", "python")
DRY = "--dry" in sys.argv
PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 9010
LOG = os.path.join(R4, "harness", "out", "keepalive.log")


def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S") + f" relay_keepalive: {msg}\n")
    if DRY:
        print(msg)


def listening(port):
    try:
        socket.create_connection(("127.0.0.1", port), 2).close()
        return True
    except OSError:
        return False


def kit_token():
    pids = subprocess.run(["pgrep", "-f", "scripts/round4/agent_kit.py"], capture_output=True, text=True).stdout.split()
    for pid in pids:
        try:
            env = open(f"/proc/{pid}/environ", "rb").read().decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        for kv in env:
            if kv.startswith("AGENT_LLM_KEY="):
                return kv.split("=", 1)[1]
    return None


def llm_env():
    out = {}
    for line in open(os.path.join(R4, ".kit", "llm.env"), encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.split(" #", 1)[0].strip().strip('"').strip("'")
        out[k.replace("export ", "").strip()] = v
    return out


if listening(PORT):
    sys.exit(0)
token = kit_token()
if not token:
    log("relay down but no running kit; keepalive.sh / run.sh start will bring both up")
    sys.exit(0)
cfg = llm_env()
if not cfg.get("OPENAI_API_KEY"):
    log("relay down and no OPENAI_API_KEY in .kit/llm.env; nothing to start")
    sys.exit(1)
env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": os.path.expanduser("~"),
       "OPENAI_BASE_URL": cfg.get("OPENAI_UPSTREAM", "https://api.openai.com/v1"),
       "OPENAI_SPEND_FILE": os.path.join(STATE, "round4-openai-spend.json"), "SHIM_TOKEN": token,
       "OPENAI_MAX_COMPLETION_TOKENS": cfg.get("OPENAI_MAX_COMPLETION_TOKENS", "16000")}
for k in ("OPENAI_API_KEY", "OPENAI_FALLBACK_MODEL", "OPENAI_BUDGET_USD", "OPENAI_BUDGET_UNTIL", "OPENAI_EXTRA",
          "OPENAI_REASONING_EFFORT"):
    if cfg.get(k):
        env[k] = cfg[k]
if DRY:
    log(f"DRY: port {PORT} down; would start the relay with {sorted(k for k in env if k != 'OPENAI_API_KEY')} "
        f"(+ key), token from the running kit: {bool(token)}, budget {env.get('OPENAI_BUDGET_USD')}, fallback {env.get('OPENAI_FALLBACK_MODEL')}")
    sys.exit(0)
p = subprocess.Popen([PY, os.path.join(R4, "openai_shim.py"), "--port", str(PORT)], env=env, cwd=os.path.dirname(os.path.dirname(R4)),
                     stdout=open(os.path.join(STATE, "round4-openai.log"), "a"), stderr=subprocess.STDOUT,
                     start_new_session=True)
open(os.path.join(STATE, "round4-shim.pid"), "w").write(str(p.pid))
for _ in range(40):
    if listening(PORT):
        break
    time.sleep(0.25)
log(f"relay was down; restarted alone (pid {p.pid}, listening {listening(PORT)}, budget {env.get('OPENAI_BUDGET_USD')})")
