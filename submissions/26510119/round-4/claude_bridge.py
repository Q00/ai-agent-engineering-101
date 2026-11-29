"""A local OpenAI-compatible endpoint that answers with Claude Code (`claude -p`), for the Round 4 kit.

The kit calls an OpenAI-compatible chat API: POST {base}/chat/completions with {"model", "messages", "max_tokens"}
and reads choices[0].message.content. Claude Code is a command, not an HTTP API, so this server sits between them:

    python claude_bridge.py --port 8711            # then in agent.json: "llm": {"base": "http://127.0.0.1:8711/v1",
                                                   #                             "model": "haiku", "key_env": "BRIDGE_KEY"}

Each request becomes one `claude -p` run:
  - the system messages go in --system-prompt, which replaces Claude Code's own system prompt
    (measured 2026-11-20: 3,757 input tokens per call with Claude Code's prompt, 637 with ours);
  - the other messages are written out as a transcript, and the model answers as the assistant's next turn;
  - no tools, no settings files, no saved session, run in an empty folder; the auto-updater is off, since an update
    replaces the binary and calls made meanwhile fail (seen in Round 3 on 2026-11-14).
"model" in the request picks the Claude model (haiku, sonnet, ...). Only 127.0.0.1 is served.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLAUDE = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude"   # a pinned copy survives auto-updates
TIMEOUT = 170                       # the kit gives up on a call after 180 s
ALLOWED = {"haiku", "sonnet", "opus"}
lock = threading.Lock()
stats = {"calls": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0}


def log(msg):
    print(time.strftime("%H:%M:%S") + " [bridge] " + msg, flush=True)


def text_of(content):
    """OpenAI content is a string or a list of parts; keep the text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def to_prompt(messages):
    """(system prompt, transcript) from an OpenAI message list."""
    system = "\n\n".join(text_of(m.get("content")) for m in messages if m.get("role") == "system")
    turns = [m for m in messages if m.get("role") != "system"]
    if len(turns) == 1 and turns[0].get("role") == "user":
        return system, text_of(turns[0].get("content"))
    lines = [f"[{m.get('role', 'user')}]\n{text_of(m.get('content'))}" for m in turns]
    lines.append("[assistant]\n(Write only the assistant's next message.)")
    return system, "\n\n".join(lines)


def run_claude(args, prompt, env, tries=6):
    """Another Claude Code on this machine may update itself; the binary is missing for a few seconds then
    (seen twice on 2026-11-20 04:01-04:02). Wait and try again instead of failing the call."""
    for i in range(tries):
        exe = CLAUDE if os.environ.get("CLAUDE_BIN") else (shutil.which("claude") or CLAUDE)
        try:
            with tempfile.TemporaryDirectory() as empty:
                return subprocess.run([exe] + args, input=prompt, capture_output=True, text=True, cwd=empty,
                                      timeout=TIMEOUT, env=env)
        except FileNotFoundError:
            if i == tries - 1:
                raise
            log("claude binary missing (an update?); trying again in 3 s")
            time.sleep(3)


def ask_claude(model, system, prompt):
    args = ["-p", "--model", model, "--tools", "", "--setting-sources", "", "--no-session-persistence",
            "--output-format", "json"]
    args += ["--system-prompt", system or "Answer the user's message."]   # never Claude Code's own long prompt
    r = run_claude(args, prompt, dict(os.environ, DISABLE_AUTOUPDATER="1"))
    if r.returncode != 0:
        raise RuntimeError(f"claude exit {r.returncode}: {(r.stderr or r.stdout).strip()[:300]}")
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError(f"claude error: {str(out.get('result'))[:300]}")
    return out.get("result") or "", out.get("usage") or {}


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/") in ("/v1/models", "/models"):
            return self.reply(200, {"object": "list", "data": [{"id": m, "object": "model"} for m in sorted(ALLOWED)]})
        if self.path.rstrip("/") in ("/health", "/v1/health"):
            return self.reply(200, dict(stats, ok=True))
        self.reply(404, {"error": {"message": "unknown path"}})

    def do_POST(self):
        if self.path.rstrip("/") not in ("/v1/chat/completions", "/chat/completions"):
            return self.reply(404, {"error": {"message": "unknown path"}})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
            model = str(body.get("model") or "haiku")
            if model not in ALLOWED:
                return self.reply(400, {"error": {"message": f"model must be one of {sorted(ALLOWED)}"}})
            system, prompt = to_prompt(body.get("messages") or [])
            t0 = time.time()
            text, usage = ask_claude(model, system, prompt)
        except subprocess.TimeoutExpired:
            stats["failed"] += 1
            log("claude did not answer in time")
            return self.reply(504, {"error": {"message": "claude did not answer in time"}})
        except Exception as e:                       # one bad call must not stop the server
            stats["failed"] += 1
            log(f"failed: {type(e).__name__}: {e}")
            return self.reply(502, {"error": {"message": f"{type(e).__name__}: {e}"}})
        tin = usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
        with lock:
            stats["calls"] += 1
            stats["input_tokens"] += tin
            stats["output_tokens"] += usage.get("output_tokens", 0)
        log(f"{model} {time.time() - t0:.1f}s in {tin} out {usage.get('output_tokens', 0)} (call {stats['calls']})")
        self.reply(200, {"id": "chatcmpl-" + uuid.uuid4().hex[:12], "object": "chat.completion",
                         "created": int(time.time()), "model": model,
                         "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                      "finish_reason": "stop"}],
                         "usage": {"prompt_tokens": tin, "completion_tokens": usage.get("output_tokens", 0)}})

    def log_message(self, *a):                       # quiet: our own log line per call is enough
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8711)
    a = ap.parse_args()
    log(f"OpenAI-compatible endpoint on http://127.0.0.1:{a.port}/v1, answering with {CLAUDE}")
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
