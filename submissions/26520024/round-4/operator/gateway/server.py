#!/usr/bin/env python3
"""An OpenAI-compatible endpoint for the Round 4 kit, answered by a Claude team (see team.py).

    python gateway/server.py --agent-dir round-4 --state state --port 8790

agent.json: "llm": {"base": "http://127.0.0.1:8790/v1", "model": "claude-team", "key_env": "R4_GATEWAY_KEY"}

POST /v1/chat/completions with model "claude-team" runs the team; any other model id (e.g. claude-haiku-5-5) is one
plain call to that model. It listens on 127.0.0.1 only and wants R4_GATEWAY_KEY as the bearer token: forged tools may
reach this computer, but their environment never holds the key, so they cannot spend the account.
"""
import argparse
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claude_cli  # noqa: E402
import router  # noqa: E402
from clock import MarketClock  # noqa: E402
from team import Team  # noqa: E402
from books import Books  # noqa: E402

TEAM_MODEL = "claude-team"
KEEPALIVE = 15                 # seconds between keep-alive spaces (the kit's socket timeout is 60)


def make_handler(team, agent_file, key):
    gate = threading.Lock()                      # the kit's mind is one loop; one completion at a time

    class H(BaseHTTPRequestHandler):
        def send(self, code, obj):
            data = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.rstrip("/") in ("/health", "/v1/health"):
                return self.send(200, {"ok": True, "brief_at": team.read_state().get("brief_at")})
            if self.path.rstrip("/") == "/books":
                return self.send(200, team.books.status() if team.books else {"error": "no books (R4_NAME unset)"})
            if self.path.rstrip("/") in ("/usage", "/v1/usage"):
                return self.send(200, dict(team.budget.today(), mode=team.budget.mode()))
            if self.path.rstrip("/") in ("/clock", "/v1/clock"):
                return self.send(200, team.market_clock.status() if team.market_clock else {"error": "no clock"})
            if self.path.rstrip("/") == "/v1/models":
                return self.send(200, {"object": "list", "data": [{"id": TEAM_MODEL, "object": "model"}]})
            self.send(404, {"error": "not found"})

        def do_POST(self):
            if self.path.rstrip("/") not in ("/v1/chat/completions", "/chat/completions"):
                return self.send(404, {"error": "not found"})
            if key and self.headers.get("authorization", "") != "Bearer " + key:
                return self.send(401, {"error": {"message": "bad gateway key"}})
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", "0"))))
            box = {}

            def work():
                try:
                    messages = body.get("messages") or []
                    model = body.get("model") or TEAM_MODEL
                    with gate:
                        if model == TEAM_MODEL:
                            agent = json.loads(Path(agent_file).read_text(encoding="utf-8"))
                            box["content"], box["role"] = team.complete(messages, agent)
                        else:
                            system = "\n\n".join(str(m["content"]) for m in messages if m.get("role") == "system")
                            box["content"] = claude_cli.call(model, system, router.render(messages))["text"]
                            box["role"] = model
                except claude_cli.ModelError as e:
                    box["error"] = f"{e.kind}: {e}"
                except Exception as e:               # the kit retries a failed completion
                    box["error"] = f"{type(e).__name__}: {e}"
            t = threading.Thread(target=work, daemon=True)
            t.start()
            # The kit reads with a 60 s socket timeout but allows 180 s per completion: the headers go out now and a
            # space every 15 s keeps the socket alive (JSON allows leading whitespace). HTTP/1.0: the body ends when
            # the connection closes, so no content-length is needed. An error is a body without "choices", which the
            # kit treats as a failed call and retries.
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            try:
                while t.is_alive():
                    t.join(KEEPALIVE)
                    if t.is_alive():
                        self.wfile.write(b" ")
                        self.wfile.flush()
                if "error" in box:
                    out = {"error": {"message": box["error"]}}
                else:
                    out = {"id": "chatcmpl-" + secrets.token_hex(8), "object": "chat.completion",
                           "created": int(time.time()), "model": f"{TEAM_MODEL}/{box['role']}",
                           "choices": [{"index": 0, "message": {"role": "assistant", "content": box["content"]},
                                        "finish_reason": "stop"}]}
                self.wfile.write(json.dumps(out, ensure_ascii=False).encode())
            except (BrokenPipeError, ConnectionResetError):
                pass                                 # the kit gave up on this completion

        def log_message(self, *a):
            pass
    return H


def main():
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--agent-dir", default=str(here / "round-4"))
    ap.add_argument("--state", default=str(here / "state"))
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--market", default=os.environ.get("R4_MARKET", "https://market.ourolabs.ai"))
    a = ap.parse_args()
    key = os.environ.get("R4_GATEWAY_KEY", "")
    if not key:
        print("[gateway] warning: R4_GATEWAY_KEY is not set; any local process can call the gateway", flush=True)
    mclock = MarketClock(a.market)
    st = mclock.measure()                              # reads the market's time; never changes this computer's
    mclock.start()
    print(f"[gateway] market clock: offset {st['offset_s']} s (market - local), error {st['error']}", flush=True)
    shop = os.environ.get("R4_NAME", "")
    books = None
    if shop:                                           # our sales and the market's prices, read from the public ledger
        books = Books(a.market, shop, Path(a.state) / "books.json", clock=mclock.now)
        books.start()
        print(f"[gateway] books for shop {shop!r}: reading the ledger in the background", flush=True)
    else:
        print("[gateway] R4_NAME is not set: no books (the team will not see its sales from the ledger)", flush=True)
    team = Team(a.agent_dir, a.state, market_clock=mclock, books=books)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(team, Path(a.agent_dir) / "agent.json", key))
    print(f"[gateway] claude-team on http://127.0.0.1:{a.port}/v1 (CLI {claude_cli.find_binary()}); "
          f"log {Path(a.agent_dir) / 'logs' / 'subagents.jsonl'}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
