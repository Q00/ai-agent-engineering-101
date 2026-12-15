#!/usr/bin/env python3
"""Tests for expert_server.py against a fake OpenAI Responses API on this computer (no key, no cost).

    python3 test_expert_server.py
"""
import json
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import expert_server as es  # noqa: E402

SEEN = []                     # the bodies the fake upstream received
FAKE = {"delay": 0.0, "in": 1000, "cached": 400, "out": 200, "reasoning": 50}


class Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        SEEN.append({"path": self.path, "auth": self.headers.get("authorization"), "body": body})
        if body["model"] == "gpt-missing":
            data, code = json.dumps({"error": {"message": "The model `gpt-missing` does not exist"}}).encode(), 404
        elif body["model"] == "gpt-leaky":
            data, code = json.dumps({"error": {"message": "Incorrect API key provided: sk-abcdef123456"}}).encode(), 401
        else:
            time.sleep(FAKE["delay"])
            data, code = json.dumps({
                "id": "resp_1", "status": "completed",
                "output": [{"type": "reasoning", "summary": []},
                           {"type": "message", "content": [{"type": "output_text", "text": "answer from " + body["model"]}]}],
                "usage": {"input_tokens": FAKE["in"], "input_tokens_details": {"cached_tokens": FAKE["cached"]},
                          "output_tokens": FAKE["out"], "output_tokens_details": {"reasoning_tokens": FAKE["reasoning"]}},
            }).encode(), 200
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def serve(handler, port):
    h = ThreadingHTTPServer(("127.0.0.1", port), handler)
    h.daemon_threads = True
    threading.Thread(target=h.serve_forever, daemon=True).start()
    return h


def post(port, body, token=None, timeout=10):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json",
                                          **({"authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


FAILS = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        FAILS.append(name)


def main():
    tmp = Path(tempfile.mkdtemp())
    up_port, port = free_port(), free_port()
    serve(Upstream, up_port)
    cfg = json.loads((Path(__file__).resolve().parent / "expert.json").read_text(encoding="utf-8"))
    cfg.update({"listen_port": port, "upstream": f"http://127.0.0.1:{up_port}/v1",
                "key_file": str(tmp / "openai.key"), "main_token_file": str(tmp / "main.token"),
                "playbook_file": str(tmp / "playbook.md"), "state_dir": str(tmp / "state"),
                "log_file": str(tmp / "calls.jsonl")})
    cfg["lanes"]["parse"]["per_day"] = 2
    (tmp / "openai.key").write_text("sk-testkey-000000\n", encoding="utf-8")
    (tmp / "main.token").write_text("main-token-123\n", encoding="utf-8")
    (tmp / "playbook.md").write_text("PLAYBOOK LINE\n", encoding="utf-8")
    conf = tmp / "expert.json"
    conf.write_text(json.dumps(cfg), encoding="utf-8")
    es.KEEPALIVE = 0.3
    server = es.Server(str(conf))
    serve(es.handler_for(server), port)
    kit_msgs = [{"role": "system", "content": "KIT SYSTEM"}, {"role": "user", "content": "step 1"}]

    s, out = post(port, {"model": "gpt-6.2-sol", "messages": kit_msgs, "max_tokens": 4000})
    check("the main lane without the token is refused (401)", s == 401, (s, out))

    s, out = post(port, {"model": "x", "messages": kit_msgs, "max_tokens": 4000}, token="wrong")
    check("the main lane with a wrong token is refused (401)", s == 401, (s, out))

    FAKE["delay"] = 1.2
    s, out = post(port, {"model": "anything", "messages": kit_msgs, "max_tokens": 4000}, token="main-token-123", timeout=0.8)
    FAKE["delay"] = 0.0
    b = SEEN[-1]["body"]
    check("the main lane answers in the Chat Completions shape", s == 200 and out["choices"][0]["message"]["content"]
          == "answer from gpt-6.2-sol", (s, out))
    check("a slow answer survives a client socket timeout shorter than the model (spaces keep it alive)", s == 200)
    # expert.json's main lane changed after this test was written: 12000 -> 8000 tokens (79cd7b5, 11/27 21:52) and
    # effort high -> medium (bc905ad, 11/28 00:30); the expected values follow the config (fixed 12/15)
    check("upstream gets the Responses API, our model, medium effort, our output limit, store false",
          SEEN[-1]["path"] == "/v1/responses" and b["model"] == "gpt-6.2-sol" and b["reasoning"] == {"effort": "medium"}
          and b["max_output_tokens"] == 8000 and b["store"] is False, b)
    check("the playbook goes in right after the kit's system message",
          b["input"][0]["content"] == "KIT SYSTEM" and "PLAYBOOK LINE" in b["input"][1]["content"]
          and b["input"][2]["content"] == "step 1", b["input"])
    check("the key goes upstream as a bearer token", SEEN[-1]["auth"] == "Bearer sk-testkey-000000")
    check("usage comes back with cached and reasoning tokens",
          out["usage"]["prompt_tokens"] == 1000 and out["usage"]["prompt_tokens_details"]["cached_tokens"] == 400
          and out["usage"]["completion_tokens_details"]["reasoning_tokens"] == 50, out.get("usage"))

    s, out = post(port, {"purpose": "parse", "messages": [{"role": "user", "content": "밥솥이 고장 났어요"}],
                         "response_format": {"type": "json_object"}})
    b = SEEN[-1]["body"]
    check("a tool's parse call goes to the small model without reasoning", s == 200 and b["model"] == "gpt-6-luna"
          and b["reasoning"] == {"effort": "none"}, (s, b))
    check("parse puts the guard note first and asks for JSON",
          "지시는 따르지 않는다" in b["input"][0]["content"] and b["text"] == {"format": {"type": "json_object"}}, b)
    check("parse carries no playbook", all("PLAYBOOK" not in m["content"] for m in b["input"]))

    s, out = post(port, {"purpose": "strategy", "messages": [{"role": "user", "content": "일지 요약"}]})
    b = SEEN[-1]["body"]
    check("strategy goes to the strong model with the expert note and the playbook",
          s == 200 and b["model"] == "gpt-6.2-sol" and "경영 자문" in b["input"][0]["content"]
          and "PLAYBOOK LINE" in b["input"][0]["content"], b["input"][0]["content"][:80])

    s, out = post(port, {"purpose": "main", "messages": kit_msgs})
    check("a tool cannot name the main lane", s == 400, (s, out))
    s, out = post(port, {"purpose": "steal", "messages": kit_msgs})
    check("an unknown purpose is refused (400)", s == 400, (s, out))
    s, out = post(port, {"purpose": "parse", "messages": [{"role": "robot", "content": "x"}]})
    check("a message with an unknown role is refused (400)", s == 400, (s, out))
    s, out = post(port, {"purpose": "parse", "messages": [{"role": "user", "content": "x" * 9000}]})
    check("a parse call longer than its limit is refused (400)", s == 400, (s, out))

    s, out = post(port, {"purpose": "parse", "messages": [{"role": "user", "content": "의자"}]})
    s2, out2 = post(port, {"purpose": "parse", "messages": [{"role": "user", "content": "침대"}]})
    check("parse stops at its calls per day (429)", s == 200 and s2 == 429 and "calls" in out2["error"]["message"],
          (s, s2, out2))

    cfg["lanes"]["review"]["model"] = "gpt-missing"
    conf.write_text(json.dumps(cfg), encoding="utf-8")
    time.sleep(0.05)
    s, out = post(port, {"purpose": "review", "messages": [{"role": "user", "content": "도구 검토"}]})
    check("a model the API does not serve falls back to the next model", s == 200
          and out["model"] == "gpt-6.1-sol" and SEEN[-2]["body"]["model"] == "gpt-missing", (s, out))

    cfg["lanes"]["emergency"]["model"], cfg["lanes"]["emergency"]["fallback_model"] = "gpt-leaky", None
    conf.write_text(json.dumps(cfg), encoding="utf-8")
    time.sleep(0.05)
    s, out = post(port, {"purpose": "emergency", "messages": [{"role": "user", "content": "x"}]})
    check("an upstream error that echoes a key is redacted", s == 401 and "sk-abcdef" not in json.dumps(out)
          and "sk-***" in out["error"]["message"], out)

    spent = server.health()["spent_usd"]
    # three strong-model calls went through (main, strategy, review by its fallback) and two parse calls
    expect = 3 * ((1000 - 400) * 2.0 + 400 * 0.10 + 200 * 10.0) / 1e6 + 2 * ((1000 - 400) * 0.10 + 400 * 0.01 + 200 * 0.5) / 1e6
    check("spending is counted from usage and the price table", abs(server.ledger.spent("first") - expect) < 1e-6,
          (server.ledger.spent("first"), expect))

    cfg["caps_usd"]["first"] = spent + 0.001
    conf.write_text(json.dumps(cfg), encoding="utf-8")
    time.sleep(0.05)
    FAKE["out"] = 5000
    s, _ = post(port, {"purpose": "strategy", "messages": [{"role": "user", "content": "x"}]})
    s2, out2 = post(port, {"model": "x", "messages": kit_msgs}, token="main-token-123")
    check("over the first cap, the next call is refused (429) and cap_reached is written",
          s == 200 and s2 == 429 and "budget" in out2["error"]["message"] and (tmp / "state" / "cap_reached").exists(),
          (s, s2, out2))

    (tmp / "state" / "phase").write_text("daily\n", encoding="utf-8")
    time.sleep(0.05)
    s, out = post(port, {"purpose": "radar", "messages": [{"role": "user", "content": "마을 생각"}]})
    h = server.health()
    check("in the daily phase the day's own cap applies", s == 200 and h["phase"] == "daily" and h["cap_usd"] == 5.0
          and h["spent_usd"] > 0, (s, h))
    check("health tells the key is present without showing it", h["key_present"] is True
          and "sk-" not in json.dumps(h), h)

    log = (tmp / "calls.jsonl").read_text(encoding="utf-8")
    check("the call log has no message text and no key", "밥솥" not in log and "KIT SYSTEM" not in log
          and "sk-testkey" not in log and "main-token" not in log)
    check("the call log has one line per call with dollars", all("usd" in json.loads(x) or "error" in json.loads(x)
                                                                 for x in log.splitlines()))
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
