import urllib.error
"""OpenAI-compatible /chat/completions on 127.0.0.1 that answers through Claude Code (`claude -p`, 다나's plan login).
If the plan call fails (limit, login, timeout), it forwards the same request to the Anthropic API (OpenAI-compatible
endpoint) with ANTHROPIC_API_KEY from runtime/strategist.env. Every call is logged to plan-proxy.jsonl with which path paid.

The Round 4 kit reads the answer with urllib (60 s per read, 180 s in all), so the proxy sends the headers at once and a
space every 15 s until the answer is ready; leading whitespace is valid JSON.

usage: python plan_proxy.py [--port 8790]
"""
import argparse
import json
import os
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "plan-proxy.jsonl"
ENV = Path.home() / "submissions/26520057/week-08/runtime/strategist.env"
API_BASE = "https://api.anthropic.com/v1"


# Model choice (다나, 11-18): Opus while the agent is still building its tools or fixing one that failed, Sonnet after.
R4 = Path(os.environ.get("R4_DIR", str(Path.home() / "submissions/26520057/round-4")))
BUILD_MODEL = RUN_MODEL = os.environ.get("PROXY_MODEL", "claude-sonnet-5-5"); TOOLS_READY = 6   # 11-24: PROXY_MODEL picks the model   # Opus 5.5 refused the kit prompt (safeguards, 11-18); switch BUILD_MODEL back if that changes


def choose_model():
    tools = [d for d in (R4 / "tools").glob("*") if d.is_dir() and not d.name.startswith(".") and (d / "forge.json").exists()]
    if len(tools) < TOOLS_READY:
        return BUILD_MODEL, f"{len(tools)} tools"
    try:
        last = json.loads((R4 / "logs/forge.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        if not last.get("passed") and time.time() - last.get("ts", 0) < 900:
            return BUILD_MODEL, f"fixing {last.get('tool')}"
    except (OSError, ValueError, IndexError):
        pass
    return RUN_MODEL, f"{len(tools)} tools"


def claude_exe():
    exe = sorted(Path.home().glob(".vscode-server/extensions/anthropic.claude-code-*-linux-x64/resources/native-binary/claude"))
    if not exe:
        raise RuntimeError("claude CLI not found")
    return str(exe[-1])


def api_key():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key and ENV.exists():
        for line in ENV.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                key = line.split("=", 1)[1].strip()
    return key


def flatten(messages):
    """System messages become the appended system prompt; the rest becomes one neutral transcript."""
    system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
    rest = [m for m in messages if m.get("role") != "system"]
    if len(rest) == 1:
        return system, rest[0].get("content", "")
    parts = ["Transcript of your current run so far. 'Your answer' lines are the JSON moves you already made; "
             "the other lines come from the kit (context, observations, messages)."]
    for m in rest:
        label = "Your answer" if m.get("role") == "assistant" else "Kit"
        parts.append(f"{label}:\n{m.get('content', '')}")
    parts.append("Give your next move as one JSON object.")
    return system, "\n\n".join(parts)


def via_plan(body, desk=False):
    system, prompt = flatten(body["messages"])
    import tempfile   # one file per request: concurrent shop_desk calls used to overwrite each other's system prompt
    fd, sp = tempfile.mkstemp(prefix="sys-", suffix=".txt", dir=HERE)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(system + ("" if desk else NO_XML))
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    r = subprocess.run([claude_exe(), "-p", "--output-format", "json", "--model", body.get("model") or "claude-sonnet-5-5",
                        "--append-system-prompt-file", sp, "--tools", "", "--strict-mcp-config", "--no-session-persistence"],
                       input=prompt, capture_output=True, text=True, timeout=170, env=env, cwd="/tmp")
    os.unlink(sp)
    out = json.loads(r.stdout or "{}")
    if r.returncode or out.get("is_error") or out.get("subtype") != "success":
        raise RuntimeError(f"rc={r.returncode} {str(out.get('result') or r.stderr)[:200]}")
    text = out.get("result") or ""
    return (unwrap(text) if desk else xml_to_json(text)), out.get("total_cost_usd", 0)


def unwrap(text):
    """shop_desk wants plain words for the customer, not a kit move: keep only args.text if a move slipped through."""
    try:
        d = json.loads(text)
        return str(d.get("args", {}).get("text") or d.get("text") or text) if isinstance(d, dict) else text
    except ValueError:
        return text


NO_XML = ("\n\nThis interface has no callable tools. Never use XML, <invoke> or function-call syntax. "
          'Answer with exactly one JSON object: {"thought": "...", "action": "<tool name>", "args": {...}}.')


def xml_to_json(text):
    """If the model wrote a Claude Code style <invoke> call, turn it into the kit's JSON move."""
    import re
    if '"action"' in text:
        return text
    m = re.search(r'<invoke name="([^"]+)">(.*?)(?:</invoke>|\Z)', text, re.S)
    if not m:
        return text
    args = {}
    for k, v in re.findall(r'<parameter name="([^"]+)">(.*?)</parameter>', m.group(2), re.S):
        try:
            args[k] = json.loads(v)
        except ValueError:
            args[k] = v.strip()
    if list(args) == ["args"] and isinstance(args["args"], dict):
        args = args["args"]
    thought = text[:m.start()].strip()[-500:] or "(converted from a tool-call answer)"
    return json.dumps({"thought": thought, "action": m.group(1), "args": args}, ensure_ascii=False)


def via_api(body):
    key = api_key()
    if not key:
        raise RuntimeError("no API key for the fallback")
    req = urllib.request.Request(API_BASE + "/chat/completions",
                                 data=json.dumps({k: body[k] for k in ("model", "messages", "max_tokens") if k in body}).encode(),
                                 headers={"authorization": "Bearer " + key, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=170) as resp:
            out = json.load(resp)
    except urllib.error.HTTPError as e:
        msg = e.read()[:400].decode('utf-8', 'replace')
        if e.code == 403 and "suspended" in msg and body.get("model") != "claude-haiku-5-5":   # 11-24: fall back while a model is suspended
            return via_api(dict(body, model="claude-haiku-5-5"))
        raise RuntimeError(f"HTTP {e.code}: {msg}")
    return out["choices"][0]["message"].get("content") or "", out.get("usage", {})


# API spend (Sonnet 5.5 list price, about $3 in / $15 out per million tokens) and Slack alerts every $10.
SPEND = HERE / "api-spend.json"


PRICE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}   # $ per million tokens in/out (다나 12-04: was Sonnet's for every call)


def api_spend(usage, model=None):
    if not usage:
        return
    pin, pout = PRICE.get(model or "", PRICE["claude-sonnet-5-5"])
    usd = usage.get("prompt_tokens", 0) * pin / 1e6 + usage.get("completion_tokens", 0) * pout / 1e6
    try:
        st = json.loads(SPEND.read_text())
    except (OSError, ValueError):
        st = {"usd": 0.0, "alerted": 0}
    st["usd"] += usd
    step = int(st["usd"] // 10)
    if step > st.get("alerted", 0):
        st["alerted"] = step
        try:
            import sys
            sys.path.insert(0, str(Path.home() / "submissions/26520057/week-08"))
            import notify
            notify.send(f":raising_hand: Round 4 에이전트의 API 비용이 ${st['usd']:.0f}를 넘었어요 (모델별 단가로 계산). "
                        "계속 둘지, 시장 무료 모델로 바꿀지 Claude에게 말해 주세요.", force=True)
        except Exception:
            pass
    SPEND.write_text(json.dumps(st))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        box, t0 = {}, time.time()
        desk = body.get("model") == "x"   # shop_desk (tools/shop_desk/logic.py) sends model "x"
        body["model"], box["why"] = choose_model()

        def work():
            try:
                if os.environ.get("PLAN_OFF") == "1":
                    raise RuntimeError("plan off")
                box["text"], box["cost"] = via_plan(body, desk)
                box["paid_by"] = "plan"
            except Exception as e:
                box["plan_error"] = str(e)[:300]
                try:   # 11-25: when the plan fails, fall back to API_FALLBACK_MODEL (Haiku), never Opus on the API
                    box["api_model"] = os.environ.get("API_FALLBACK_MODEL") or body["model"]
                    box["text"], box["usage"] = via_api(dict(body, model=box["api_model"]))
                    if desk:
                        box["text"] = unwrap(box["text"])
                    box["paid_by"] = "api"
                except Exception as e2:
                    box["error"] = str(e2)[:300]
        th = threading.Thread(target=work, daemon=True)
        th.start()
        while th.is_alive():
            th.join(15)
            if th.is_alive():
                try:
                    self.wfile.write(b" ")
                    self.wfile.flush()
                except OSError:
                    return
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(t0), "seconds": round(time.time() - t0, 1), "model": body.get("model"),
                                "why": box.get("why"), "paid_by": box.get("paid_by", "failed"), "plan_list_usd": box.get("cost"),
                                "api_usage": box.get("usage"), "api_model": box.get("api_model"), "plan_error": box.get("plan_error"),
                                "error": box.get("error")}, ensure_ascii=False) + "\n")
        api_spend(box.get("usage"), box.get("api_model"))
        if "text" in box:
            out = {"id": f"plan-{int(t0)}", "object": "chat.completion", "model": body.get("model"),
                   "choices": [{"index": 0, "message": {"role": "assistant", "content": box["text"]}, "finish_reason": "stop"}]}
        else:
            out = {"error": {"message": box.get("error", "unknown")}}
        self.wfile.write(json.dumps(out, ensure_ascii=False).encode())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    a = ap.parse_args()
    print(f"plan proxy on http://127.0.0.1:{a.port}/v1", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
