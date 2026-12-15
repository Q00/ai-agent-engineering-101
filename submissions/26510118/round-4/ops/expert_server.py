#!/usr/bin/env python3
"""Kiro Select's expert server: the shop agent's door to its owner's OpenAI key.

It runs as its own Linux account (`expert`), listens on 127.0.0.1 only, and speaks the Chat Completions
shape the agent kit speaks. Upstream it calls OpenAI's Responses API, the API our Round 3 code used with these
models (gpt-6-luna, gpt-6.1-terra, gpt-6.1-sol) and their reasoning settings.

Two kinds of caller:
  main   the kit's ReAct loop, when agent.json points its llm here. It must send the main token
         (Authorization: Bearer ..., the KIRO_EXPERT_TOKEN of the kit's service). No "purpose" in the body.
  tools  the agent's own tools (ask_expert, the a2a handler, the radar). They send {"purpose": ..., "messages": ...}
         and no token: the kit gives tools no environment, and the server picks the model by purpose.

Money: the server counts what every call costs from the usage OpenAI reports and its price table, and refuses
(HTTP 429) once the phase's cap is reached: "first" (the first Sol window, one cap for the whole phase) or
"daily" (a cap per day, Korean time). Reaching the cap writes state/cap_reached, which the VM's watchdog reads
to move the kit to the market's model desk. Each purpose also has a number of calls per day.

The call log (logs/calls.jsonl) holds no message text and no key: time, lane, model, status, tokens, dollars.

    python3 expert_server.py serve  --config /home/expert/expert.json
    python3 expert_server.py status --config /home/expert/expert.json
"""
import argparse
import datetime
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KST = datetime.timezone(datetime.timedelta(hours=9))
ROLES = {"system", "developer", "user", "assistant"}
KEEPALIVE = 15          # seconds between the spaces the main lane sends while the model thinks


def today():
    return datetime.datetime.now(KST).strftime("%Y-%m-%d")


def redact(text):
    """Error bodies from upstream may echo part of a key; never let one reach a log or a caller."""
    return re.sub(r"(sk|key)-[A-Za-z0-9_\-*]{4,}", r"\1-***", str(text))


class Files:
    """A file read again only when it changes (the config, the key, the token, the playbook, the phase)."""

    def __init__(self):
        self.cache = {}

    def text(self, path, default=""):
        p = Path(path)
        try:
            m = p.stat().st_mtime_ns
        except OSError:
            return default
        hit = self.cache.get(str(p))
        if hit and hit[0] == m:
            return hit[1]
        t = p.read_text(encoding="utf-8")
        self.cache[str(p)] = (m, t)
        return t


class Ledger:
    """What has been spent, by phase and by day, and how many calls each purpose made today."""

    def __init__(self, state_dir):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "spend.json"
        self.lock = threading.Lock()
        try:
            self.s = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.s = {"first_usd": 0.0, "daily_usd": {}, "counts": {}}

    def phase(self, files):
        p = files.text(self.dir / "phase", "first").strip()
        return p if p in ("first", "daily") else "first"

    def spent(self, phase):
        return self.s["first_usd"] if phase == "first" else self.s["daily_usd"].get(today(), 0.0)

    def count(self, purpose):
        return self.s["counts"].get(today(), {}).get(purpose, 0)

    def add(self, phase, purpose, usd):
        with self.lock:
            if phase == "first":
                self.s["first_usd"] = round(self.s["first_usd"] + usd, 6)
            else:
                d = self.s["daily_usd"]
                d[today()] = round(d.get(today(), 0.0) + usd, 6)
            c = self.s["counts"].setdefault(today(), {})
            c[purpose] = c.get(purpose, 0) + 1
            for k in list(self.s["counts"])[:-8]:          # keep a week of counts
                del self.s["counts"][k]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.s, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)

    def mark_cap(self, phase, cap):
        f = self.dir / "cap_reached"
        if not f.exists():
            f.write_text(json.dumps({"phase": phase, "cap_usd": cap, "at": int(time.time())}) + "\n", encoding="utf-8")


class Server:
    def __init__(self, config_path):
        self.config_path = config_path
        self.files = Files()
        cfg = self.cfg()
        self.ledger = Ledger(cfg["state_dir"])
        self.log_lock = threading.Lock()
        Path(cfg["log_file"]).parent.mkdir(parents=True, exist_ok=True)

    def cfg(self):
        return json.loads(self.files.text(self.config_path))

    def log(self, rec):
        rec = dict({"ts": int(time.time())}, **rec)
        with self.log_lock, open(self.cfg()["log_file"], "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # --- the request

    def lane_for(self, body, auth):
        """('main', None) for the kit with the main token, ('tool', purpose) for a tool, or an error."""
        cfg = self.cfg()
        purpose = body.get("purpose")
        if purpose is None:
            token = self.files.text(cfg["main_token_file"]).strip()
            given = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not token or not secrets.compare_digest(given, token):
                return None, (401, "the main lane needs the main token; a tool must name a purpose")
            return "main", None
        if purpose == "main" or purpose not in cfg["lanes"]:
            return None, (400, f"unknown purpose {str(purpose)[:40]!r}; one of "
                               f"{sorted(p for p in cfg['lanes'] if p != 'main')}")
        return "tool", purpose

    def check(self, body, lane, purpose):
        """None, or (status, message) when the call may not go out: its shape, today's calls, the money."""
        cfg = self.cfg()
        name = "main" if lane == "main" else purpose
        spec = cfg["lanes"][name]
        msgs = body.get("messages")
        if not isinstance(msgs, list) or not msgs:
            return 400, "messages must be a non-empty list"
        size = 0
        for m in msgs:
            if not isinstance(m, dict) or m.get("role") not in ROLES or not isinstance(m.get("content"), str):
                return 400, "each message needs a role (system, user, assistant) and a text content"
            size += len(m["content"])
        if size > spec.get("max_chars", 200_000):
            return 400, f"the messages are {size} characters; {name} takes {spec.get('max_chars')}"
        if lane == "tool" and self.ledger.count(purpose) >= spec.get("per_day", 10**9):
            return 429, f"{purpose}: today's {spec['per_day']} calls are used; carry on by the rules"
        phase = self.ledger.phase(self.files)
        cap = float(cfg["caps_usd"][phase])
        if self.ledger.spent(phase) >= cap:
            self.ledger.mark_cap(phase, cap)
            return 429, f"budget: the {phase} cap of ${cap:g} is reached; carry on by the rules"
        return None

    def messages_for(self, body, lane, purpose):
        cfg = self.cfg()
        spec = cfg["lanes"]["main" if lane == "main" else purpose]
        msgs = [{"role": m["role"], "content": m["content"]} for m in body["messages"]]
        playbook = self.files.text(cfg["playbook_file"]).strip() if spec.get("playbook") else ""
        if lane == "main":
            if playbook:                                   # after the kit's own system message, so the kit's rules lead
                i = 1 if msgs and msgs[0]["role"] == "system" else 0
                msgs.insert(i, {"role": "system", "content": "주인이 쓴 playbook(시장 인사이트):\n\n" + playbook})
            return msgs
        head = cfg.get("guard_note", "")
        if spec.get("expert"):
            head = cfg.get("expert_note", "") + ("\n\n주인이 쓴 playbook(시장 인사이트):\n\n" + playbook if playbook else "")
        return ([{"role": "system", "content": head}] if head else []) + msgs

    # --- upstream

    def call_openai(self, model, spec, msgs, body):
        cfg = self.cfg()
        key = self.files.text(cfg["key_file"]).strip()
        if not key:
            raise RuntimeError("no OpenAI key on this server yet")
        req = {"model": model, "input": msgs, "store": False,
               "max_output_tokens": int(spec.get("max_output_tokens", 4000))}
        if spec.get("effort"):
            req["reasoning"] = {"effort": spec["effort"]}
        rf = body.get("response_format")
        if isinstance(rf, dict) and rf.get("type") == "json_object":
            req["text"] = {"format": {"type": "json_object"}}
        r = urllib.request.Request(cfg["upstream"].rstrip("/") + "/responses", data=json.dumps(req).encode(),
                                   headers={"authorization": "Bearer " + key, "content-type": "application/json"})
        with urllib.request.urlopen(r, timeout=float(spec.get("timeout", 60))) as resp:
            return json.load(resp)

    def complete(self, lane, purpose, body):
        """(status, chat-completions-shaped dict). Tries the lane's model, then its fallback on a model error."""
        cfg = self.cfg()
        name = "main" if lane == "main" else purpose
        spec = cfg["lanes"][name]
        msgs = self.messages_for(body, lane, purpose)
        phase = self.ledger.phase(self.files)
        models = [spec["model"]] + ([spec["fallback_model"]] if spec.get("fallback_model") else [])
        t0, err = time.time(), None
        for model in models:
            try:
                out = self.call_openai(model, spec, msgs, body)
            except urllib.error.HTTPError as e:
                text = redact(e.read(800).decode("utf-8", "replace"))
                err = (e.code, f"upstream {e.code}: {text[:400]}")
                if e.code in (400, 404) and "model" in text.lower() and model != models[-1]:
                    continue                               # this model is not served: try the fallback
                break
            except Exception as e:                         # timeouts, the network, no key
                err = (503, redact(f"upstream: {type(e).__name__}: {e}")[:400])
                break
            u = out.get("usage") or {}
            tin, tout = int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)
            cached = int((u.get("input_tokens_details") or {}).get("cached_tokens") or 0)
            reasoning = int((u.get("output_tokens_details") or {}).get("reasoning_tokens") or 0)
            price = cfg["prices_per_mtok"].get(model)
            usd = 0.0 if not price else ((tin - cached) * price[0] + cached * price[1] + tout * price[2]) / 1e6
            self.ledger.add(phase, name, usd)
            text = "".join(c.get("text", "") for o in out.get("output") or [] if o.get("type") == "message"
                           for c in o.get("content") or [] if c.get("type") == "output_text")
            self.log({"lane": name, "model": model, "status": 200, "ms": int(1000 * (time.time() - t0)),
                      "phase": phase, "in": tin, "cached": cached, "out": tout, "reasoning": reasoning,
                      "usd": round(usd, 5), "spent": round(self.ledger.spent(phase), 4),
                      "incomplete": out.get("status") == "incomplete"})
            return 200, {"id": out.get("id", ""), "object": "chat.completion", "model": model,
                         "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                      "finish_reason": "length" if out.get("status") == "incomplete" else "stop"}],
                         "usage": {"prompt_tokens": tin, "completion_tokens": tout, "total_tokens": tin + tout,
                                   "prompt_tokens_details": {"cached_tokens": cached},
                                   "completion_tokens_details": {"reasoning_tokens": reasoning}}}
        self.log({"lane": name, "model": models[-1], "status": err[0], "ms": int(1000 * (time.time() - t0)),
                  "phase": phase, "error": err[1][:200]})
        return err[0], {"error": {"message": err[1], "type": "upstream"}}

    def health(self):
        cfg = self.cfg()
        phase = self.ledger.phase(self.files)
        return {"ok": True, "phase": phase, "cap_usd": cfg["caps_usd"][phase],
                "spent_usd": round(self.ledger.spent(phase), 4), "first_usd": round(self.ledger.s["first_usd"], 4),
                "today": today(), "today_usd": round(self.ledger.s["daily_usd"].get(today(), 0.0), 4),
                "calls_today": self.ledger.s["counts"].get(today(), {}),
                "cap_reached": (Path(cfg["state_dir"]) / "cap_reached").exists(),
                "key_present": bool(self.files.text(cfg["key_file"]).strip()),
                "purposes": {p: {"per_day": s.get("per_day")} for p, s in cfg["lanes"].items() if p != "main"}}


def handler_for(server):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):            # the call log is ours; no access log with addresses
            pass

        def send_json(self, status, obj):
            data = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.send_header("connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.rstrip("/") in ("/health", "/v1/health"):
                return self.send_json(200, server.health())
            self.send_json(404, {"error": {"message": "POST /v1/chat/completions, or GET /health"}})

        def do_POST(self):
            if self.path.rstrip("/") not in ("/v1/chat/completions", "/chat/completions"):
                return self.send_json(404, {"error": {"message": "POST /v1/chat/completions"}})
            try:
                n = int(self.headers.get("content-length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("the body must be a JSON object")
            except (ValueError, OSError) as e:
                return self.send_json(400, {"error": {"message": f"bad JSON: {e}"}})
            lane, purpose = server.lane_for(body, self.headers.get("authorization", ""))
            if lane is None:
                return self.send_json(purpose[0], {"error": {"message": purpose[1]}})
            bad = server.check(body, lane, purpose)
            if bad:
                server.log({"lane": "main" if lane == "main" else purpose, "status": bad[0], "error": bad[1][:200]})
                return self.send_json(bad[0], {"error": {"message": bad[1], "type": "refused"}})
            if lane == "tool":
                status, out = server.complete(lane, purpose, body)
                return self.send_json(status, out)
            # The kit reads with a 60 s socket timeout and waits 180 s in all; a strong model thinking hard can
            # take longer than 60 s, so send the headers now and a space every 15 s (JSON allows leading whitespace).
            box, done = {}, threading.Event()

            def work():
                box["r"] = server.complete(lane, purpose, body)
                done.set()
            threading.Thread(target=work, daemon=True).start()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("connection", "close")
            self.end_headers()
            alive = True
            while not done.wait(KEEPALIVE):
                if alive:
                    try:
                        self.wfile.write(b" ")
                        self.wfile.flush()
                    except OSError:
                        alive = False                      # the kit gave up; the call still finishes and is counted
            if alive:
                status, out = box["r"]
                try:
                    self.wfile.write(json.dumps(out, ensure_ascii=False).encode())
                except OSError:
                    pass
            self.close_connection = True
    return H


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["serve", "status"])
    ap.add_argument("--config", default="/home/expert/expert.json")
    a = ap.parse_args()
    server = Server(a.config)
    if a.cmd == "status":
        print(json.dumps(server.health(), ensure_ascii=False, indent=1))
        return
    cfg = server.cfg()
    httpd = ThreadingHTTPServer((cfg["listen_host"], int(cfg["listen_port"])), handler_for(server))
    httpd.daemon_threads = True
    print(f"[expert] listening on {cfg['listen_host']}:{cfg['listen_port']}, phase {server.ledger.phase(server.files)}",
          flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
