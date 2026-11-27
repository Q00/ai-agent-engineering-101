#!/usr/bin/env python3
"""A local relay between the Round 4 kit and OpenAI's Chat Completions, so the kit can use GPT-6 models unchanged.

The kit sends {"model", "messages", "max_tokens": 4000} to <AGENT_LLM_BASE>/chat/completions. OpenAI documents
max_tokens as "deprecated in favor of max_completion_tokens", and max_completion_tokens counts reasoning tokens too,
with reasoning_effort defaulting to "medium" (developers.openai.com/api/reference/resources/chat, read 2026-11-27).
A 4,000-token budget can then be spent on thinking before a forged tool's code is written. This relay forwards each
call to OpenAI with:
  - max_completion_tokens = max(the kit's max_tokens, OPENAI_MAX_COMPLETION_TOKENS), default 16000
  - reasoning_effort = OPENAI_REASONING_EFFORT when set (gpt-6.1-terra and gpt-6-luna take none..max,
    gpt-6.2-sol and gpt-6.2-astra low..max)

It listens on 127.0.0.1 only and answers only requests whose bearer token is SHIM_TOKEN (a random value run.sh makes
at each start), so a forged tool that reaches 127.0.0.1 cannot spend the key. The key comes from OPENAI_API_KEY in
this process's environment; run.sh does not pass it to the kit.

    OPENAI_API_KEY=sk-... SHIM_TOKEN=<random> python openai_shim.py --port 9010
"""
import argparse
import http.server
import json
import os
import secrets
import time
import urllib.error
import urllib.request

UPSTREAM = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
KEY = os.environ.get("OPENAI_API_KEY", "")
TOKEN = os.environ.get("SHIM_TOKEN", "")
MIN_TOKENS = int(os.environ.get("OPENAI_MAX_COMPLETION_TOKENS", "16000"))
EFFORT = os.environ.get("OPENAI_REASONING_EFFORT", "").strip()


class Handler(http.server.BaseHTTPRequestHandler):
    def answer(self, code, data):
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self.answer(404, b'{"error": {"message": "only /v1/chat/completions"}}')
        if not TOKEN or not secrets.compare_digest(self.headers.get("authorization", ""), "Bearer " + TOKEN):
            return self.answer(401, b'{"error": {"message": "shim: wrong token"}}')
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)))
        except ValueError:
            return self.answer(400, b'{"error": {"message": "shim: the body is not JSON"}}')
        body["max_completion_tokens"] = max(int(body.pop("max_tokens", 0) or 0), MIN_TOKENS)
        if EFFORT and "reasoning_effort" not in body:
            body["reasoning_effort"] = EFFORT
        req = urllib.request.Request(UPSTREAM + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"authorization": "Bearer " + KEY, "content-type": "application/json",
                                              "user-agent": "agent-market-kit/openai-shim"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=170) as r:
                code, data = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, data = e.code, e.read()
        except Exception as e:                          # the network or OpenAI is away: the kit logs it and retries
            code, data = 502, json.dumps({"error": {"message": f"shim: {type(e).__name__}: {e}"}}).encode()
        note = ""
        try:
            out = json.loads(data)
            u = out.get("usage") or {}
            note = (f"in {u.get('prompt_tokens')} (cached {(u.get('prompt_tokens_details') or {}).get('cached_tokens')}), "
                    f"out {u.get('completion_tokens')} (reasoning "
                    f"{(u.get('completion_tokens_details') or {}).get('reasoning_tokens')}), "
                    f"finish {((out.get('choices') or [{}])[0]).get('finish_reason')}")
            if code >= 400:
                note = str((out.get("error") or {}).get("message"))[:300]
        except (ValueError, AttributeError, IndexError):
            pass
        print(f"{time.strftime('%F %T')} [openai] {body.get('model')} {code} {time.time() - t0:.1f} s {note}", flush=True)
        self.answer(code, data)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description="local relay from the Round 4 kit to OpenAI Chat Completions")
    ap.add_argument("--port", type=int, default=9010)
    a = ap.parse_args()
    if not KEY or not TOKEN:
        raise SystemExit("[openai] set OPENAI_API_KEY and SHIM_TOKEN")
    print(f"[openai] relay on http://127.0.0.1:{a.port}/v1 -> {UPSTREAM}, max_completion_tokens >= {MIN_TOKENS}, "
          f"reasoning_effort {EFFORT or '(OpenAI default)'}", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
