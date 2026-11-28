"""A local OpenAI-compatible proxy between the kit and Gemini's OpenAI endpoint.

Why: the kit reads only choices[0].message.content and waits at most 60 s for the first byte. Gemini, called as the kit
calls it, often (a) answers with a native tool_call and an empty content, although no tools are defined, (b) stops with
MALFORMED_FUNCTION_CALL and no content, or (c) spends the whole max_tokens on thinking and returns nothing. The kit
treats all three as "no move found" and calls again without logging it. Measured on 2026-11-28: 9 of 28 replayed calls
were usable.

What it does to each POST /chat/completions:
  - adds reasoning_effort (PROXY_REASONING, default "low") unless the request sets one,
  - turns a tool_call answer into the JSON move the kit expects: {"thought": "", "action": <name>, "args": {...}},
  - declares the kit's moves as real functions (PROXY_DECLARE_TOOLS=0 turns it off): the five fixed moves with their
    args typed, and every tool named in the request ("Your tools:" / "Your tools now:" rows, "Tools your app gives you"
    rows) with {thought, args_json}. Gemini reaches for a function call whatever the prompt says; with the functions
    declared its call is well formed and the proxy turns it into the kit's move. Replay of the agent's own 20:03-20:10
    run on 2026-11-28 (the step after read_tool, 6 calls each): JSON mode 0/6 usable (5 MALFORMED_FUNCTION_CALL),
    tool_choice "none" with a dummy function 0/6, declared and typed 6/6 (0 MALFORMED, median 19 s),
  - otherwise asks for JSON mode (response_format json_object; PROXY_JSON_MODE=0 turns it off),
  - calls again when the answer has no move, while the whole call stays under PROXY_DEADLINE seconds (default 170,
    below the kit's 180 s cap on a model call). The kit's socket gives up after 60 s without a byte, so when no answer
    is ready after PROXY_KEEPALIVE_AFTER seconds (default 40) the proxy sends the 200 headers and then one space every
    15 s until the answer is written (json.load skips leading whitespace; the kit's comment expects this). Past the
    deadline it returns the last answer and the kit retries as before,
  - appends one line per call to logs/proxy.jsonl (attempt outcomes and seconds; no prompt text, no key).
The kit's Authorization header is passed through. When it carries no key (the kit inherits start_round4.sh's
environment, read once at its start, so a key added to .env later never reaches it), the proxy adds the key from its
own environment, chosen as below.

POST /handler/chat/completions is a second route, for forged tools (the A2A handler) that want a model call of their own
outside the Mind's single queue. The kit starts tools with an empty environment, so a tool has no key; this route adds
the key from the proxy's own environment (PROXY_KEY_ENV, default GEMINI_API_KEY; start_round4.sh loads .env), so the key
stays in the environment and never in a file. It answers only callers on 127.0.0.1. The body is a plain OpenAI chat
request; "model" is always agent.json's llm.model (whatever the tool sends), "max_tokens" to PROXY_HANDLER_MAX_TOKENS (2048), reasoning_effort to
"low". An empty answer is retried while the call stays under PROXY_HANDLER_DEADLINE seconds (default 20, below the
handler's 30 s timeout). Logged like the kit's calls with "route": "handler", without prompt text.

Upstream by model (2026-11-28): a model with "gemini" in its name (or "models/...") goes to Gemini's OpenAI endpoint
with GEMINI_API_KEY; any other model (gpt-6-luna) goes to https://api.openai.com/v1 with OPENAI_API_KEY. For OpenAI the
proxy renames max_tokens to max_completion_tokens (the kit always sends max_tokens, which gpt-6-luna refuses with 400
unsupported_parameter) and leaves the function declarations out (they are a Gemini workaround; gpt-6-luna answers the
kit's JSON move as asked). --upstream / PROXY_UPSTREAM and PROXY_KEY_ENV override the choice. Since the handler route
reads agent.json's model per call, switching the model needs no proxy restart.

Run: python gemini_proxy.py [--port 8790] [--upstream <base>]
agent.json: "llm": {"base": "http://127.0.0.1:8790", "model": "models/gemini-4-neon", "key_env": "GEMINI_API_KEY"}
"""
import argparse
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = Path(os.environ.get("PROXY_LOG") or HERE / "logs" / "proxy.jsonl")
REASONING = os.environ.get("PROXY_REASONING", "low")
MAX_TOKENS = os.environ.get("PROXY_MAX_TOKENS", "4096")
DEADLINE = float(os.environ.get("PROXY_DEADLINE", "170"))
KEEPALIVE_AFTER = float(os.environ.get("PROXY_KEEPALIVE_AFTER", "40"))
JSON_MODE = os.environ.get("PROXY_JSON_MODE", "1") != "0"
DECLARE_TOOLS = os.environ.get("PROXY_DECLARE_TOOLS", "1") != "0"
UPSTREAM = "https://generativelanguage.googleapis.com/v1beta/openai"
OPENAI_UPSTREAM = "https://api.openai.com/v1"
KEY_ENV_OVERRIDE = os.environ.get("PROXY_KEY_ENV", "")


def pick(model, override=None):
    """(upstream base, key env name, is_gemini) for a model name."""
    gem_model = "gemini" in (model or "") or (model or "").startswith("models/")
    up = override or (UPSTREAM if gem_model else OPENAI_UPSTREAM)
    is_gemini = "generativelanguage.googleapis.com" in up
    return up, KEY_ENV_OVERRIDE or ("GEMINI_API_KEY" if is_gemini else "OPENAI_API_KEY"), is_gemini


def token_param(body, is_gemini):
    """OpenAI's reasoning models (gpt-6-luna) refuse max_tokens and any temperature/top_p but the default: the handler
    sent temperature 0.1 and got 400 on all 11 calls 22:26-23:25 (2026-11-28), so every customer got the keyword
    fallback."""
    if not is_gemini:
        if "max_tokens" in body:
            body["max_completion_tokens"] = body.pop("max_tokens")
        for k in ("temperature", "top_p"):
            body.pop(k, None)
HANDLER_MAX_TOKENS = int(os.environ.get("PROXY_HANDLER_MAX_TOKENS", "2048"))
HANDLER_DEADLINE = float(os.environ.get("PROXY_HANDLER_DEADLINE", "20"))


def default_model():
    try:
        return (json.loads((HERE / "agent.json").read_text(encoding="utf-8")).get("llm") or {}).get("model") or ""
    except (OSError, ValueError):
        return ""


def has_move(text):
    return '"action"' in (text or "")


STR = {"type": "string"}
LIST = {"type": "array", "items": STR}
THOUGHT = {"type": "string", "description": "your reasoning for this move, in Korean"}


def obj(props, required):
    return {"type": "object", "properties": dict(props, thought=THOUGHT), "required": required}


FIXED_DECLS = {                                     # the kit's FORMAT, as function schemas
    "forge_tool": ("Build or replace a tool (see the Fixed moves text for logic.py and test.py).", obj({
        "name": STR, "description": STR, "logic": STR, "test": STR,
        "permission": {"type": "object", "properties": {
            "network": LIST, "write": LIST, "identity": LIST, "wallet": LIST, "handles": LIST,
            "pay_limit": {"type": "integer"}, "timeout": {"type": "integer"}}}}, ["name", "description", "logic", "test"])),
    "read_tool": ("The files of one of your tools.", obj({"name": STR}, ["name"])),
    "reply": ("Answer a message waiting for you.", obj({
        "to": STR, "text": STR, "state": {"type": "string", "enum": ["input_required", "completed", "rejected"]},
        "data_json": {"type": "string", "description": "optional data part as one JSON object"}}, ["to", "text"])),
    "write_note": ("Remember something for later runs.", obj({"text": STR}, ["text"])),
    "sleep": ("End this run and wake up after some seconds (30 to 3600), or earlier when a message comes.",
              obj({"seconds": {"type": "integer"}, "why": STR}, ["seconds"])),
}
TOOL_ROW = re.compile(r"^- ([a-z0-9_]+) \(v\d+, used \d+, failed \d+\): (.*)$", re.M)
APP_ROW = re.compile(r"^- ([a-z0-9_]+): (.*)$", re.M)


def kit_tools(messages):
    """[(name, description)] of the forged and app tools the request names."""
    found = {}
    for m in messages:
        if m.get("role") != "user" or not isinstance(m.get("content"), str):
            continue
        text = m["content"]
        for part in ("Your tools:\n", "Your tools now:\n"):
            i = text.find(part)
            if i >= 0:
                for n, d in TOOL_ROW.findall(text[i:]):
                    found[n] = d
        i = text.find("Tools your app gives you")
        if i >= 0:
            block = text[i:].split("\n\n", 1)[0]
            for n, d in APP_ROW.findall(block):
                found.setdefault(n, d)
    return [(n, d) for n, d in found.items() if n not in FIXED_DECLS]


def declarations(messages):
    out = [{"type": "function", "function": {"name": n, "description": d, "parameters": p}}
           for n, (d, p) in FIXED_DECLS.items()]
    for n, d in kit_tools(messages):
        out.append({"type": "function", "function": {"name": n, "description": d[:500], "parameters": obj({
            "args_json": {"type": "string", "description": "this tool's args as one JSON object; {} when it takes none"}},
            ["args_json"])}})
    return out


def to_move(message):
    """The kit's JSON move from a native tool_call, or None."""
    calls = message.get("tool_calls") or []
    if not calls:
        return None
    fn = calls[0].get("function") or {}
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except ValueError:
        args = {}
    if not fn.get("name"):
        return None
    args = args if isinstance(args, dict) else {}
    thought = str(args.pop("thought", "") or "")
    for key, into in (("args_json", None), ("data_json", "data")):
        if key in args:
            raw = args.pop(key)
            try:
                val = json.loads(raw) if isinstance(raw, str) and raw.strip() else (raw or {})
            except ValueError:
                val = {}
            if into is None:
                args = dict(args, **val) if isinstance(val, dict) else args
            elif val:
                args[into] = val
    return json.dumps({"thought": thought, "action": fn["name"], "args": args}, ensure_ascii=False)


def upstream_call(url, body, auth, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"authorization": auth, "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return d[0] if isinstance(d, list) else d


def complete(body, auth, override):
    """Returns (status, response dict, attempts)."""
    body = dict(body)
    upstream, key_env, is_gemini = pick(body.get("model"), override)
    if auth.strip() in ("", "Bearer") and os.environ.get(key_env):
        auth = "Bearer " + os.environ[key_env]
    body.setdefault("reasoning_effort", REASONING)
    if is_gemini and DECLARE_TOOLS and "tools" not in body:
        body["tools"] = declarations(body.get("messages") or [])
        body.setdefault("tool_choice", "auto")
    elif JSON_MODE:
        body.setdefault("response_format", {"type": "json_object"})
    if os.environ.get("PROXY_MAX_TOKENS"):          # set: overrides the kit's fixed max_tokens (thinking counts too)
        body["max_tokens"] = int(MAX_TOKENS)
    else:
        body.setdefault("max_tokens", int(MAX_TOKENS))
    token_param(body, is_gemini)
    url = upstream.rstrip("/") + "/chat/completions"
    start, attempts, last = time.time(), [], None
    while True:
        left = DEADLINE - (time.time() - start)
        if left < 3:
            break
        t = time.time()
        try:
            d = upstream_call(url, body, auth, timeout=left)
        except urllib.error.HTTPError as e:
            attempts.append({"outcome": f"http {e.code}", "s": round(time.time() - t, 1)})
            if e.code in (429, 500, 502, 503, 504) and DEADLINE - (time.time() - start) > 8:
                time.sleep(2)
                continue
            return e.code, {"error": {"code": e.code, "message": e.read(600).decode("utf-8", "replace")}}, attempts
        except Exception as e:                      # timeout or network: give the kit an empty answer, it retries
            attempts.append({"outcome": type(e).__name__, "s": round(time.time() - t, 1)})
            break
        last = d
        choice = (d.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        outcome = {"s": round(time.time() - t, 1), "finish": choice.get("finish_reason"),
                   "out": (d.get("usage") or {}).get("completion_tokens")}
        if has_move(msg.get("content")):
            attempts.append(dict(outcome, outcome="ok"))
            return 200, d, attempts
        move = to_move(msg)
        if move:
            msg["content"] = move
            msg.pop("tool_calls", None)
            choice["finish_reason"] = "stop"
            attempts.append(dict(outcome, outcome="tool_call->move"))
            return 200, d, attempts
        attempts.append(dict(outcome, outcome="no move"))
    if last is None:
        last = {"choices": [{"index": 0, "message": {"role": "assistant", "content": ""}, "finish_reason": "stop"}]}
    return 200, last, attempts


def complete_for_handler(body, override):
    """A forged tool's own model call: the proxy's key, a short deadline, retries on an empty answer."""
    body = dict(body)
    body["model"] = default_model() or body.get("model") or ""   # the tool's own value ("default") is a 404 at Gemini
    upstream, key_env, is_gemini = pick(body["model"], override)
    key = os.environ.get(key_env, "")
    if not key:
        return 503, {"error": {"message": f"proxy: {key_env} is not set in the proxy's environment"}}, []
    body.setdefault("max_tokens", HANDLER_MAX_TOKENS)
    body.setdefault("reasoning_effort", REASONING)
    token_param(body, is_gemini)
    url = upstream.rstrip("/") + "/chat/completions"
    start, attempts, last = time.time(), [], None
    while True:
        left = HANDLER_DEADLINE - (time.time() - start)
        if left < 2:
            break
        t = time.time()
        try:
            d = upstream_call(url, body, "Bearer " + key, timeout=left)
        except urllib.error.HTTPError as e:
            attempts.append({"outcome": f"http {e.code}", "s": round(time.time() - t, 1)})
            if e.code in (429, 500, 502, 503, 504) and HANDLER_DEADLINE - (time.time() - start) > 5:
                time.sleep(1)
                continue
            return e.code, {"error": {"code": e.code, "message": e.read(600).decode("utf-8", "replace")}}, attempts
        except Exception as e:
            attempts.append({"outcome": type(e).__name__, "s": round(time.time() - t, 1)})
            break
        last = d
        choice = (d.get("choices") or [{}])[0]
        outcome = {"s": round(time.time() - t, 1), "finish": choice.get("finish_reason"),
                   "out": (d.get("usage") or {}).get("completion_tokens")}
        if ((choice.get("message") or {}).get("content") or "").strip():
            attempts.append(dict(outcome, outcome="ok"))
            return 200, d, attempts
        attempts.append(dict(outcome, outcome="empty"))
    if last is None:
        return 504, {"error": {"message": f"proxy: no answer within {HANDLER_DEADLINE:g} s"}}, attempts
    return 200, last, attempts


def log(row):
    try:
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def make_handler(upstream):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            path = self.path.rstrip("/")
            if not path.endswith("/chat/completions"):
                self.send_error(404)
                return
            handler_route = path.startswith("/handler/")
            if handler_route and self.client_address[0] not in ("127.0.0.1", "::1"):
                self.send_error(403)
                return
            t = time.time()
            box = {}

            def work():
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("content-length", "0"))))
                    if handler_route:
                        box["r"] = complete_for_handler(body, upstream)
                    else:
                        box["r"] = complete(body, self.headers.get("authorization", ""), upstream)
                except Exception as e:
                    box["r"] = 500, {"error": {"message": f"proxy: {type(e).__name__}: {e}"}}, []
            th = threading.Thread(target=work, daemon=True)
            th.start()
            th.join(None if handler_route else KEEPALIVE_AFTER)
            kept = th.is_alive()
            try:
                if kept:                                # headers now, then a space every 15 s: the kit's socket stays open
                    self.send_response(200)
                    self.send_header("content-type", "application/json")
                    self.send_header("connection", "close")
                    self.end_headers()
                    while th.is_alive():
                        self.wfile.write(b" ")
                        self.wfile.flush()
                        th.join(15)
                status, out, attempts = box["r"]
                data = json.dumps(out, ensure_ascii=False).encode()
                if not kept:
                    self.send_response(status)
                    self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(data)))
                    self.end_headers()
                self.wfile.write(data)
                gone = None
            except OSError as e:                        # the kit gave up (its 180 s cap) or went away
                th.join()
                status, out, attempts = box.get("r") or (0, None, [])
                gone = type(e).__name__
            row = {"ts": round(t, 1), "s": round(time.time() - t, 1), "status": status, "attempts": attempts}
            if handler_route:
                row["route"] = "handler"
            if kept:
                row["keepalive"] = True
            if gone:
                row["client_gone"] = gone
            log(row)

        def log_message(self, *a):
            pass
    return H


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--upstream", default=os.environ.get("PROXY_UPSTREAM") or None)
    a = p.parse_args()
    up, key_env, _ = pick(default_model(), a.upstream)
    print(f"gemini_proxy on 127.0.0.1:{a.port}; agent.json model {default_model() or '?'} -> {up} "
          f"(reasoning_effort={REASONING}, deadline {DEADLINE} s; /handler route: key from {key_env} "
          f"{'set' if os.environ.get(key_env) else 'NOT set'}, deadline {HANDLER_DEADLINE:g} s)", flush=True)
    ThreadingHTTPServer.request_queue_size = 64     # default 5: a burst of 8 connections got resets
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(a.upstream)).serve_forever()
