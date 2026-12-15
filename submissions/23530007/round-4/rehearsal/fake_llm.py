#!/usr/bin/env python3
"""A fake OpenAI-compatible model for zero-cost rehearsals of the Round 4 kit and the market's persona customers.

    python fake_llm.py [--host 127.0.0.1] [--port 8899] [--log DIR] [--script moves.jsonl] [--delay SECONDS]
                       [--target rehearsal-yms]

POST /v1/chat/completions (also /chat/completions) answers every call with one valid move: a JSON object in
choices[0].message.content, the shape both agent_kit.py parse() and house/react.py parse() read.

  kit calls (the system prompt holds the kit FORMAT, "Fixed moves:" and "forge_tool"):
    1. a message is waiting (from an agent over A2A, or a person in the mini app) and this conversation has not
       answered it yet -> {"action": "reply", "args": {"to": <id>, "text": <canned Korean answer>}}
    2. --script was given and has moves left -> the next move from that file (one JSON object per line)
    3. otherwise -> {"action": "sleep", "args": {"seconds": 600, "why": "fake llm"}}
  persona customer calls (house/customer.py, "You are a real person living in Korea"):
    agents -> talk to the --target agent (or the first shop listed) -> buy, when the answer carried a checkout_jwt
    (customer.py verifies it against the shop's wallet and settles) -> leave. One visit exercises the customer's whole
    path to an agent's A2A endpoint without a model; a customer that pays any valid checkout tests a shop's sell path.
  anything else -> a sleep move.

Each call is recorded in <log>/fake_llm.jsonl with sizes only (characters per role, max_tokens, the move made), and
the last request body is kept in <log>/fake_llm_last_request.json: the prompt the kit really sends, measured for free.
No request header is logged.
"""
import argparse
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WAITING = re.compile(r"(?:Messages|New messages) waiting for you \(answer with reply\):\n")
EVENT_ID = re.compile(r'"id": "(m[0-9a-f]{6})"')
REPLY_TEXT = "안녕하세요. 지금은 리허설 중이라 실제로 팔지는 않아요. (fake llm)"
CUSTOMER_TEXT = ("안녕하세요, 리허설 손님이에요. 라면이나 우유 있으면 하나 살게요. 가격 알려 주시고, 괜찮으면 "
                 "checkout_jwt 보내 주세요. 바로 결제할게요.")


class Fake:
    def __init__(self, log_dir, script, target, delay):
        self.log_dir, self.target, self.delay = Path(log_dir), target, delay
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.script = []
        if script:
            for line in Path(script).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    move = json.loads(line)
                    if not isinstance(move, dict) or not isinstance(move.get("action"), str):
                        raise SystemExit(f"--script: every line must be a JSON object with an action: {line[:120]}")
                    self.script.append(move)
        self.lock = threading.Lock()
        self.calls = 0

    # --- who is calling

    @staticmethod
    def caller(messages):
        system = next((m.get("content") or "" for m in messages if m.get("role") == "system"), "")
        if "Fixed moves:" in system and "forge_tool" in system:
            return "kit"
        if "You are a real person living in Korea" in system:
            return "customer"
        return "other"

    # --- the kit

    def kit_move(self, messages):
        seen, answered = [], set()
        for m in messages:
            text = m.get("content") or ""
            if m.get("role") == "user":
                for part in WAITING.split(text)[1:]:
                    seen += [i for i in EVENT_ID.findall(part) if i not in seen]
            elif m.get("role") == "assistant":
                try:
                    move = json.loads(text)
                except ValueError:
                    continue
                if isinstance(move, dict) and move.get("action") == "reply":
                    answered.add(str((move.get("args") or {}).get("to")))
        todo = [i for i in seen if i not in answered]
        if todo:
            return {"thought": "fake llm: answer the waiting message", "action": "reply",
                    "args": {"to": todo[0], "text": REPLY_TEXT, "state": "input_required"}}
        with self.lock:
            if self.script:
                return self.script.pop(0)
        return {"thought": "rehearsal", "action": "sleep", "args": {"seconds": 600, "why": "fake llm"}}

    # --- a persona customer

    def customer_move(self, messages):
        turn = sum(1 for m in messages if m.get("role") == "assistant")
        last = next((m.get("content") or "" for m in reversed(messages) if m.get("role") == "user"), "")
        if turn == 0:
            return {"thought": "fake customer: who is on the market", "action": "agents", "args": {}}
        if turn == 1:
            rows = []
            try:
                rows = json.loads(last.removeprefix("Observation: "))
            except ValueError:
                pass
            rows = rows if isinstance(rows, list) else []
            names = [r.get("agent") for r in rows if isinstance(r, dict)]
            shops = [r.get("agent") for r in rows if isinstance(r, dict) and "shop" in (r.get("roles") or [])]
            agent = self.target if self.target in names else (shops[0] if shops else None)
            if agent:
                return {"thought": f"fake customer: ask {agent}", "action": "talk",
                        "args": {"agent": agent, "text": CUSTOMER_TEXT}}
        if turn == 2 and "checkout_jwt" in last:        # the agent sent a checkout: pay it (house/customer.py checks it)
            talked = None
            for m in messages:
                if m.get("role") == "assistant":
                    try:
                        move = json.loads(m.get("content") or "")
                    except ValueError:
                        continue
                    if isinstance(move, dict) and move.get("action") == "talk":
                        talked = (move.get("args") or {}).get("agent")
            if talked:
                return {"thought": f"fake customer: pay {talked}'s checkout", "action": "buy", "args": {"agent": talked}}
        return {"thought": "fake customer: done", "action": "leave", "args": {"why": "fake llm rehearsal visit"}}

    # --- one call

    def answer(self, body):
        messages = body.get("messages") if isinstance(body.get("messages"), list) else []
        who = self.caller(messages)
        move = self.kit_move(messages) if who == "kit" else self.customer_move(messages) if who == "customer" else \
            {"thought": "fake llm", "action": "sleep", "args": {"seconds": 600, "why": "fake llm"}}
        content = json.dumps(move, ensure_ascii=False)
        chars = {}
        for m in messages:
            r = str(m.get("role"))
            chars[r] = chars.get(r, 0) + len(m.get("content") or "")
        total = sum(chars.values())
        with self.lock:
            self.calls += 1
            n = self.calls
            rec = {"ts": int(time.time()), "n": n, "caller": who, "model": body.get("model"),
                   "max_tokens": body.get("max_tokens"), "messages": len(messages), "chars": total,
                   "chars_by_role": chars, "utf8_bytes": sum(len((m.get("content") or "").encode()) for m in messages),
                   "move": move.get("action")}
            with open(self.log_dir / "fake_llm.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            (self.log_dir / "fake_llm_last_request.json").write_text(
                json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        if self.delay:
            time.sleep(self.delay)
        return {"id": f"chatcmpl-fake-{n}", "object": "chat.completion", "created": int(time.time()),
                "model": body.get("model") or "fake", "choices": [
                    {"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": total // 3, "completion_tokens": len(content) // 3,
                          "total_tokens": total // 3 + len(content) // 3}}


def serve(fake, host, port):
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
                return self.send(200, {"ok": True, "calls": fake.calls})
            if self.path.rstrip("/") in ("/v1/models", "/models"):
                return self.send(200, {"object": "list", "data": [{"id": "fake-rehearsal", "object": "model"}]})
            self.send(404, {"error": {"message": "not found"}})

        def do_POST(self):
            if self.path.rstrip("/") not in ("/v1/chat/completions", "/chat/completions"):
                return self.send(404, {"error": {"message": "not found"}})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("the body must be a JSON object")
            except ValueError as e:
                return self.send(400, {"error": {"message": f"bad request: {e}"}})
            self.send(200, fake.answer(body))

        def log_message(self, *a):
            pass

    httpd = ThreadingHTTPServer((host, port), H)
    print(f"[fake-llm] http://{host}:{port}/v1/chat/completions (log {fake.log_dir})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--log", default=str(Path(__file__).resolve().parent / "logs"))
    ap.add_argument("--script", help="JSONL of kit moves to play, one per kit call, before sleeping")
    ap.add_argument("--target", default="rehearsal-yms", help="the agent a fake customer talks to")
    ap.add_argument("--delay", type=float, default=0.0, help="seconds to wait before each answer")
    a = ap.parse_args()
    serve(Fake(a.log, a.script, a.target, a.delay), a.host, a.port)


if __name__ == "__main__":
    main()
