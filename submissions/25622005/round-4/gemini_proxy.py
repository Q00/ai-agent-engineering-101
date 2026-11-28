"""A local OpenAI-compatible proxy between the kit and Gemini's OpenAI endpoint.

Why: the kit reads only choices[0].message.content and waits at most 60 s for the first byte. Gemini, called as the kit
calls it, often (a) answers with a native tool_call and an empty content, although no tools are defined, (b) stops with
MALFORMED_FUNCTION_CALL and no content, or (c) spends the whole max_tokens on thinking and returns nothing. The kit
treats all three as "no move found" and calls again without logging it. Measured on 2026-11-28: 9 of 28 replayed calls
were usable.

What it does to each POST /chat/completions:
  - adds reasoning_effort (PROXY_REASONING, default "low") unless the request sets one,
  - turns a tool_call answer into the JSON move the kit expects: {"thought": "", "action": <name>, "args": {...}},
  - asks for JSON mode (response_format json_object; PROXY_JSON_MODE=0 turns it off): the kit's FORMAT wants one JSON
    object anyway, and in JSON mode Gemini stops reaching for a function call. Replayed forge_tool step (rewrite a
    tool from its read_tool output), 10 calls each on 2026-11-28: plain 3/10 valid, 7 MALFORMED_FUNCTION_CALL; JSON mode
    9/10 valid, 1 MALFORMED,
  - calls again when the answer has no move, while the whole call stays under PROXY_DEADLINE seconds (default 170,
    below the kit's 180 s cap on a model call). The kit's socket gives up after 60 s without a byte, so when no answer
    is ready after PROXY_KEEPALIVE_AFTER seconds (default 40) the proxy sends the 200 headers and then one space every
    15 s until the answer is written (json.load skips leading whitespace; the kit's comment expects this). Past the
    deadline it returns the last answer and the kit retries as before,
  - appends one line per call to logs/proxy.jsonl (attempt outcomes and seconds; no prompt text, no key).
The kit's Authorization header is passed through: the proxy holds no key for the kit's calls.

POST /handler/chat/completions is a second route, for forged tools (the A2A handler) that want a model call of their own
outside the Mind's single queue. The kit starts tools with an empty environment, so a tool has no key; this route adds
the key from the proxy's own environment (PROXY_KEY_ENV, default GEMINI_API_KEY; start_round4.sh loads .env), so the key
stays in the environment and never in a file. It answers only callers on 127.0.0.1. The body is a plain OpenAI chat
request; "model" is always agent.json's llm.model (whatever the tool sends), "max_tokens" to PROXY_HANDLER_MAX_TOKENS (2048), reasoning_effort to
"low". An empty answer is retried while the call stays under PROXY_HANDLER_DEADLINE seconds (default 20, below the
handler's 30 s timeout). Logged like the kit's calls with "route": "handler", without prompt text.

Run: python gemini_proxy.py [--port 8790] [--upstream https://generativelanguage.googleapis.com/v1beta/openai]
agent.json: "llm": {"base": "http://127.0.0.1:8790", "model": "models/gemini-4-neon", "key_env": "GEMINI_API_KEY"}
"""
import argparse
import json
import os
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
UPSTREAM = "https://generativelanguage.googleapis.com/v1beta/openai"
KEY_ENV = os.environ.get("PROXY_KEY_ENV", "GEMINI_API_KEY")
HANDLER_MAX_TOKENS = int(os.environ.get("PROXY_HANDLER_MAX_TOKENS", "2048"))
HANDLER_DEADLINE = float(os.environ.get("PROXY_HANDLER_DEADLINE", "20"))


def default_model():
    try:
        return (json.loads((HERE / "agent.json").read_text(encoding="utf-8")).get("llm") or {}).get("model") or ""
    except (OSError, ValueError):
        return ""


def has_move(text):
    return '"action"' in (text or "")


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
    return json.dumps({"thought": "", "action": fn["name"], "args": args if isinstance(args, dict) else {}},
                      ensure_ascii=False)


def upstream_call(url, body, auth, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"authorization": auth, "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return d[0] if isinstance(d, list) else d


def complete(body, auth, upstream):
    """Returns (status, response dict, attempts)."""
    body = dict(body)
    body.setdefault("reasoning_effort", REASONING)
    if JSON_MODE:
        body.setdefault("response_format", {"type": "json_object"})
    if os.environ.get("PROXY_MAX_TOKENS"):          # set: overrides the kit's fixed max_tokens (thinking counts too)
        body["max_tokens"] = int(MAX_TOKENS)
    else:
        body.setdefault("max_tokens", int(MAX_TOKENS))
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


def complete_for_handler(body, upstream):
    """A forged tool's own model call: the proxy's key, a short deadline, retries on an empty answer."""
    key = os.environ.get(KEY_ENV, "")
    if not key:
        return 503, {"error": {"message": f"proxy: {KEY_ENV} is not set in the proxy's environment"}}, []
    body = dict(body)
    body["model"] = default_model() or body.get("model") or ""   # the tool's own value ("default") is a 404 at Gemini
    body.setdefault("max_tokens", HANDLER_MAX_TOKENS)
    body.setdefault("reasoning_effort", REASONING)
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
    p.add_argument("--upstream", default=UPSTREAM)
    a = p.parse_args()
    print(f"gemini_proxy on 127.0.0.1:{a.port} -> {a.upstream} (reasoning_effort={REASONING}, deadline {DEADLINE} s; "
          f"/handler route: key from {KEY_ENV} {'set' if os.environ.get(KEY_ENV) else 'NOT set'}, "
          f"deadline {HANDLER_DEADLINE:g} s)", flush=True)
    ThreadingHTTPServer.request_queue_size = 64     # default 5: a burst of 8 connections got resets
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(a.upstream)).serve_forever()
