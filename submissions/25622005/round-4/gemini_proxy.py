"""A local OpenAI-compatible proxy between the kit and Gemini's OpenAI endpoint.

Why: the kit reads only choices[0].message.content and waits at most 60 s for the first byte. Gemini, called as the kit
calls it, often (a) answers with a native tool_call and an empty content, although no tools are defined, (b) stops with
MALFORMED_FUNCTION_CALL and no content, or (c) spends the whole max_tokens on thinking and returns nothing. The kit
treats all three as "no move found" and calls again without logging it. Measured on 2026-11-28: 9 of 28 replayed calls
were usable.

What it does to each POST /chat/completions:
  - adds reasoning_effort (PROXY_REASONING, default "low") unless the request sets one,
  - turns a tool_call answer into the JSON move the kit expects: {"thought": "", "action": <name>, "args": {...}},
  - calls again when the answer has no move, while the whole call stays under PROXY_DEADLINE seconds (default 50, below
    the kit's 60 s read timeout); past that it returns the last answer and the kit retries as before,
  - appends one line per call to logs/proxy.jsonl (attempt outcomes and seconds; no prompt text, no key).
The kit's Authorization header is passed through: the proxy holds no key.

Run: python gemini_proxy.py [--port 8790] [--upstream https://generativelanguage.googleapis.com/v1beta/openai]
agent.json: "llm": {"base": "http://127.0.0.1:8790", "model": "models/gemini-4-neon", "key_env": "GEMINI_API_KEY"}
"""
import argparse
import json
import os
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = Path(os.environ.get("PROXY_LOG") or HERE / "logs" / "proxy.jsonl")
REASONING = os.environ.get("PROXY_REASONING", "low")
MAX_TOKENS = os.environ.get("PROXY_MAX_TOKENS", "4096")
DEADLINE = float(os.environ.get("PROXY_DEADLINE", "50"))
UPSTREAM = "https://generativelanguage.googleapis.com/v1beta/openai"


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
            if not self.path.rstrip("/").endswith("/chat/completions"):
                self.send_error(404)
                return
            t = time.time()
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("content-length", "0"))))
                status, out, attempts = complete(body, self.headers.get("authorization", ""), upstream)
            except Exception as e:
                status, out, attempts = 500, {"error": {"message": f"proxy: {type(e).__name__}: {e}"}}, []
            log({"ts": round(t, 1), "s": round(time.time() - t, 1), "status": status, "attempts": attempts})
            data = json.dumps(out, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    return H


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--upstream", default=UPSTREAM)
    a = p.parse_args()
    print(f"gemini_proxy on 127.0.0.1:{a.port} -> {a.upstream} (reasoning_effort={REASONING}, deadline {DEADLINE} s)",
          flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(a.upstream)).serve_forever()
