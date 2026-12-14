#!/usr/bin/env python3
"""A local relay between the Round 4 kit and OpenAI's Chat Completions, so the kit can use GPT-6 models unchanged,
inside a fixed budget.

The kit sends {"model", "messages", "max_tokens": 4000} to <AGENT_LLM_BASE>/chat/completions. OpenAI documents
max_tokens as "deprecated in favor of max_completion_tokens", and max_completion_tokens counts reasoning tokens too,
with reasoning_effort defaulting to "medium" (developers.openai.com/api/reference/resources/chat, read 2026-11-27).
A 4,000-token budget can then be spent on thinking before a forged tool's code is written. This relay forwards each
call to OpenAI with:
  - max_completion_tokens = max(the kit's max_tokens, OPENAI_MAX_COMPLETION_TOKENS), default 16000
  - reasoning_effort = OPENAI_REASONING_EFFORT when set (gpt-6.1-terra and gpt-6-luna take none..max,
    gpt-6.2-sol and gpt-6.2-astra low..max)

Budget (optional; on when OPENAI_BUDGET_USD and OPENAI_FALLBACK_MODEL are set). Each call costs, from its usage:
(uncached input x input price + cached input x cached price + output x output price). The relay keeps the running
total in OPENAI_SPEND_FILE. Today's share is what was left at the start of today divided by the days left until
OPENAI_BUDGET_UNTIL (that day included). While today's spend is under today's share the kit's model is used; past
it, OPENAI_FALLBACK_MODEL. Once the whole budget is spent, only the fallback model is used.
OPENAI_EXTRA ("2026-11-28=1.20", comma separated) raises one day's share by that many dollars for a day of rebuilding;
the total budget does not change, so the later days' shares shrink by themselves.

It listens on 127.0.0.1 only and answers only requests whose bearer token is SHIM_TOKEN (a random value run.sh makes
at each start), so a forged tool that reaches 127.0.0.1 cannot spend the key. The key comes from OPENAI_API_KEY in
this process's environment; run.sh does not pass it to the kit.

    OPENAI_API_KEY=sk-... SHIM_TOKEN=<random> python openai_shim.py --port 9010
"""
import argparse
import datetime
import http.server
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request

UPSTREAM = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
KEY = os.environ.get("OPENAI_API_KEY", "")
TOKEN = os.environ.get("SHIM_TOKEN", "")
MIN_TOKENS = int(os.environ.get("OPENAI_MAX_COMPLETION_TOKENS", "16000"))
EFFORT = os.environ.get("OPENAI_REASONING_EFFORT", "").strip()
FALLBACK = os.environ.get("OPENAI_FALLBACK_MODEL", "").strip()
BUDGET = float(os.environ.get("OPENAI_BUDGET_USD", "0") or 0)
UNTIL = os.environ.get("OPENAI_BUDGET_UNTIL", "").strip()
SPEND_FILE = os.environ.get("OPENAI_SPEND_FILE", "").strip()
EXTRA = {}                                              # date -> dollars added to that day's share
for part in os.environ.get("OPENAI_EXTRA", "").split(","):
    day, _, usd = part.strip().partition("=")
    try:
        EXTRA[datetime.date.fromisoformat(day).isoformat()] = float(usd)
    except ValueError:
        pass

# USD per 1M tokens: input, cached input, output. OpenAI's prices as OpenRouter listed them on 2026-11-27.
PRICES = {
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00),
    "gpt-6.2-astra": (8.00, 0.40, 40.00),
}
UNKNOWN_PRICE = (8.00, 0.40, 40.00)                     # a model not listed is counted at the flagship's price
LOCK = threading.Lock()


def today():
    return datetime.date.today().isoformat()


def load():
    try:
        with open(SPEND_FILE, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    s.setdefault("total", 0.0)
    s.setdefault("days", {})
    s.setdefault("calls", {})
    return s


def save(s):
    tmp = SPEND_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, SPEND_FILE)


def choose(requested):
    """(model to call, a note on the budget)."""
    if not (BUDGET and FALLBACK and SPEND_FILE):
        return requested, ""
    s = load()
    spent_today = s["days"].get(today(), 0.0)
    if s["total"] >= BUDGET:
        return FALLBACK, f"budget ${BUDGET:.2f} spent"
    days_left = 1
    if UNTIL:
        days_left = max(1, (datetime.date.fromisoformat(UNTIL) - datetime.date.today()).days + 1)
    share = (BUDGET - (s["total"] - spent_today)) / days_left + EXTRA.get(today(), 0.0)
    note = f"today ${spent_today:.3f} of ${share:.3f}, total ${s['total']:.3f} of ${BUDGET:.2f}"
    return (requested if spent_today < share else FALLBACK), note


def cost(model, usage):
    p_in, p_cached, p_out = PRICES.get(model, UNKNOWN_PRICE)
    prompt = int(usage.get("prompt_tokens") or 0)
    cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    out = int(usage.get("completion_tokens") or 0)
    return ((prompt - cached) * p_in + cached * p_cached + out * p_out) / 1e6


def record(model, usd):
    if not SPEND_FILE:
        return
    s = load()
    s["total"] = round(s["total"] + usd, 6)
    s["days"][today()] = round(s["days"].get(today(), 0.0) + usd, 6)
    s["calls"][model] = s["calls"].get(model, 0) + 1
    save(s)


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
        with LOCK:
            model, budget_note = choose(body.get("model"))
        body["model"] = model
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
        note, usd = "", 0.0
        try:
            out = json.loads(data)
            u = out.get("usage") or {}
            if u:
                usd = cost(model, u)
                with LOCK:
                    record(model, usd)
            note = (f"in {u.get('prompt_tokens')} (cached {(u.get('prompt_tokens_details') or {}).get('cached_tokens')}), "
                    f"out {u.get('completion_tokens')} (reasoning "
                    f"{(u.get('completion_tokens_details') or {}).get('reasoning_tokens')}), "
                    f"finish {((out.get('choices') or [{}])[0]).get('finish_reason')}, ${usd:.5f}")
            if code >= 400:
                note = str((out.get("error") or {}).get("message"))[:300]
        except (ValueError, AttributeError, IndexError):
            pass
        print(f"{time.strftime('%F %T')} [openai] {model} {code} {time.time() - t0:.1f} s {note}"
              + (f" | {budget_note}" if budget_note else ""), flush=True)
        self.answer(code, data)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description="local relay from the Round 4 kit to OpenAI Chat Completions")
    ap.add_argument("--port", type=int, default=9010)
    a = ap.parse_args()
    if not KEY or not TOKEN:
        raise SystemExit("[openai] set OPENAI_API_KEY and SHIM_TOKEN")
    budget = (f", budget ${BUDGET:.2f} until {UNTIL or 'today'} then {FALLBACK}" if BUDGET and FALLBACK and SPEND_FILE
              else ", no budget")
    print(f"[openai] relay on http://127.0.0.1:{a.port}/v1 -> {UPSTREAM}, max_completion_tokens >= {MIN_TOKENS}, "
          f"reasoning_effort {EFFORT or '(OpenAI default)'}{budget}", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
