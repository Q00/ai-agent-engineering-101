#!/usr/bin/env python3
"""An OpenAI-compatible endpoint on this computer that answers with the user's subscriptions, for the Round 4 kit.

The kit calls one model through POST <base>/chat/completions. This relay takes that call and answers it with, in order:
  (11/24: Claude Opus 5.5 then Sonnet 5.5 from agent.json, codex gpt-6.2-sol, Copilot CLI on auto, then OpenRouter)
  1. Claude Code (`claude -p`, the logged-in subscription; ANTHROPIC_API_KEY is removed so no API key is billed),
  2. GPT through the Codex CLI (the logged-in ChatGPT plan), when Claude fails (a usage limit, an outage),
  3. a free OpenRouter model, when both fail (OPENROUTER_API_KEY; costs nothing).
Every call and every fallback is written to logs/llm-relay.jsonl (backend, ok, seconds, sizes; never the prompt), so a
fallback is never silent (Round 3, 11/9: a reviewer failed silently for 2.5 h).

    export RELAY_KEY=$(python3 -c "import secrets; print(secrets.token_hex(16))")
    python llm_relay.py                        # listens on 127.0.0.1:8790
    agent.json: "llm": {"base": "http://127.0.0.1:8790/v1", "model": "claude-sonnet", "key_env": "RELAY_KEY"}

The relay listens on 127.0.0.1 only and answers only a request that carries RELAY_KEY. The kit runs forged tools with
an environment that holds no keys, so a tool cannot use the relay to call a model on its own.

Settings (environment): RELAY_PORT (8790), RELAY_ORDER (claude,codex,openrouter), RELAY_CLAUDE_MODEL (from the
request's model "claude-<alias>", else sonnet), RELAY_GPT_MODEL (gpt-6.1-sol), RELAY_FREE_MODEL
(nvidia/nemotron-3.5-super-vl:free), RELAY_DEADLINE (170 s, under the kit's 180 s cap).
"""
import json
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "logs" / "llm-relay.jsonl"
EMPTY = tempfile.mkdtemp(prefix="round4-relay-")      # no project CLAUDE.md, AGENTS.md or settings are picked up
PORT = int(os.environ.get("RELAY_PORT", "8790"))
ORDER = [b.strip() for b in os.environ.get("RELAY_ORDER", "claude,claude-alt,codex,copilot,openrouter").split(",") if b.strip()]
# gen3 F: the order is flag relay.order in .kit/flags.json (RELAY_ORDER, when set, still wins), read for every request
# so a change needs no restart. The kit logs its changes to logs/flags.jsonl; the relay only reads. Without flags.py
# (a gen2 kit folder) ORDER above is used as before.
try:
    import sys
    sys.path[:0] = [str(HERE / "kit"), str(HERE)]       # the shop has kit/flags.py; kit-gen3 has it next to this file
    import flags
    flags.init(HERE, log=lambda line: print(line, flush=True))
except Exception as e:                                  # never a reason for the relay not to answer
    flags = None
    print(f"[relay] flags not read ({type(e).__name__}: {e}); order from RELAY_ORDER or the default", flush=True)


def order():
    """gen3 F: the backends for this request."""
    if flags is None:
        return ORDER
    return [b.strip() for b in flags.get("relay.order").split(",") if b.strip() in BACKENDS] or ORDER
GPT_MODEL = os.environ.get("RELAY_GPT_MODEL", "gpt-6.2-sol")             # the newest of the sol line (11/24)
COPILOT_MODEL = os.environ.get("RELAY_COPILOT_MODEL", "auto")           # the user's choice (11/24): Copilot picks
FREE_MODEL = os.environ.get("RELAY_FREE_MODEL", "nvidia/nemotron-3.5-super-vl:free")
DEADLINE = float(os.environ.get("RELAY_DEADLINE", "170"))
ONE_AT_A_TIME = threading.Lock()                         # the kit's mind calls one at a time; keep it that way
ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "RELAY_KEY")}


def log(entry):
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(entry, ts=int(time.time())), ensure_ascii=False) + "\n")


def transcript(messages):
    """The chat as one prompt for a CLI that takes a single text: the system part first, then each turn labelled."""
    system = "\n\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "system")
    turns = [f"[{m.get('role')}]\n{m.get('content') or ''}" for m in messages if m.get("role") != "system"]
    return (f"{system}\n\n--- the conversation so far ---\n\n" + "\n\n".join(turns)
            + "\n\n--- your turn ---\nWrite only the assistant's next message.")


def run(cmd, timeout, stdin_text=None):
    """stdout of one CLI call, or raise with the reason."""
    # its own process group, so a timeout ends the CLI's children too (11/23 test: a timed-out codex left its child
    # running after the wrapper was killed)
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=EMPTY, env=ENV,
                         start_new_session=True)
    try:
        out, err = p.communicate(stdin_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.communicate()
        # the exception's text holds the whole command, prompt included; the log keeps no prompt (11/23 test)
        raise RuntimeError(f"{cmd[0]} did not answer within {timeout:.0f} s") from None
    out = (out or "").strip()
    if p.returncode != 0 or not out:
        raise RuntimeError(f"exit {p.returncode}: {error_lines(err or out)}")
    return out


def error_lines(text):
    """gen3 (B2): the CLI's own error lines, never its head. codex prints a banner ("Reading additional input from
    stdin...", workdir, model, ...) and then echoes the whole prompt to stderr, so the first 300 characters were the
    banner on every failure (418 of 419 codex failures, 11/29-11/30) and the real reason sat after the prompt. Only lines
    that name an error are kept, so the prompt echo never reaches logs/llm-relay.jsonl."""
    lines = [l.strip() for l in (text or "").splitlines()]
    errs = [l for l in lines                             # a line that starts like an error: a prompt line seldom does
            if re.match(r"(?i)^(error|fatal)\b|^\[?\d{4}-\d\d-\d\dT[\d:.]+Z?\]? +error\b|^thread '.*' panicked", l)]
    if errs:
        return " | ".join(dict.fromkeys(errs))[-300:]   # the last 300 characters: the final error is the one to read
    return f"no error line in {len(text or '')} characters of output (prompt echo not logged)"


def claude_models(model):
    """(primary, fallback) Claude models: agent.json's llm.model and llm.fallback_model, read on every call, so the
    model changes without restarting the kit, which reads agent.json once (11/24: Opus 5.5 first, then Sonnet 5.5,
    both at their default effort). The model the kit sends is used only when agent.json names no Claude model."""
    try:
        llm = json.loads((HERE / "agent.json").read_text(encoding="utf-8")).get("llm") or {}
    except (OSError, ValueError):
        llm = {}
    primary = llm.get("model") if str(llm.get("model", "")).startswith("claude-") else model
    return primary, llm.get("fallback_model") or ""


def cli_model(model):
    """A full model id goes to the CLI as is; the short names of the first setup map to the CLI's aliases."""
    short = {"claude-sonnet": "sonnet", "claude-opus": "opus", "claude-haiku": "haiku"}
    return short.get(model) or (model if model.startswith("claude-") else (flags.get("relay.claude_model") if flags is not None else os.environ.get("RELAY_CLAUDE_MODEL", "sonnet")))   # 12/09 flag


def claude_alt(messages, model, timeout):
    primary, fallback = claude_models(model)
    if not fallback or fallback == primary:
        raise RuntimeError("no fallback Claude model in agent.json")
    return claude(messages, fallback, timeout, resolved=True)


def claude(messages, model, timeout, resolved=False):
    """The kit's system message goes in Claude's system slot and only the conversation in the user turn (11/24: with
    the system part pasted into the user turn, the safeguards flagged 8 of 25 calls in the first hour, the more often
    the longer the run; it read like instructions smuggled into a user message)."""
    alias = cli_model(model if resolved else claude_models(model)[0])
    system = "\n\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "system")
    turns = [m for m in messages if m.get("role") != "system"]
    cmd = ["claude", "-p", "--model", alias, "--tools", "", "--setting-sources", "", "--no-session-persistence"]
    if system:
        cmd += ["--system-prompt", system]
    return run(cmd, timeout, transcript(turns))


def codex(messages, model, timeout):
    # gen3 (B2, GEN3.md 6.8): the prompt on stdin ("-") and the answer from -o, as the course kit's cli_model.py does
    # (12/02: 45/45 calls of 20k characters answered, median 5.6 s). The answer file is per call (calls run in parallel).
    fd, last = tempfile.mkstemp(prefix="codex-last-", suffix=".txt", dir=EMPTY)
    os.close(fd)
    cmd = ["codex", "exec", "-m", GPT_MODEL, "--skip-git-repo-check", "-s", "read-only", "--ephemeral",
           "--ignore-user-config", "-c", "project_doc_max_bytes=0", "--color", "never", "-o", last, "-"]
    try:
        out = run(cmd, timeout, stdin_text=transcript(messages))
        try:
            return Path(last).read_text(encoding="utf-8").strip() or out
        except OSError:
            return out
    finally:
        try:
            os.unlink(last)
        except OSError:
            pass


def copilot(messages, model, timeout):
    """GitHub Copilot CLI, one prompt, no tools, no MCP servers, no custom instructions, from an empty folder."""
    cmd = ["copilot", "-p", transcript(messages), "-s", "--model", COPILOT_MODEL, "--available-tools", "",
           "--disable-builtin-mcps", "--no-custom-instructions", "--no-color", "--stream", "off"]
    return run(cmd, timeout)


def openrouter(messages, model, timeout):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("no OPENROUTER_API_KEY")
    body = json.dumps({"model": FREE_MODEL, "messages": messages, "max_tokens": 4000}).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body,
                                 headers={"authorization": "Bearer " + key, "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = (json.load(r)["choices"][0]["message"].get("content") or "").strip()
    if not out:
        raise RuntimeError("empty answer")
    return out


BACKENDS = {"claude": claude, "claude-alt": claude_alt, "codex": codex, "copilot": copilot, "openrouter": openrouter}


def model_of(name, model):
    if name == "claude":
        return claude_models(model)[0]
    if name == "claude-alt":
        return claude_models(model)[1]
    if name == "copilot":
        return "copilot:" + COPILOT_MODEL
    return GPT_MODEL if name == "codex" else FREE_MODEL if name == "openrouter" else model


def answer(messages, model):
    """The first backend that answers within the deadline: (text, backend), or (None, None)."""
    now = order()                                       # gen3 F
    order_ = now if not model.startswith("gpt") else ["codex"] + [b for b in now if b != "codex"]
    start, size = time.time(), sum(len(str(m.get("content") or "")) for m in messages)
    for i, name in enumerate(order_):
        left = (flags.get("relay.deadline") if flags is not None else DEADLINE) - (time.time() - start)   # 12/09 flag
        if left < 10:
            log({"backend": name, "ok": False, "why": "no time left", "chars_in": size})
            break
        t = time.time()
        try:
            text = BACKENDS[name](messages, model, left)
            log({"backend": name, "model": model_of(name, model), "ok": True, "secs": round(time.time() - t, 1), "chars_in": size,
                 "chars_out": len(text), "fallback": i > 0})
            if i > 0:
                print(f"[relay] answered by {name} after {i} failed backend(s)", flush=True)
            return text, name
        except Exception as e:                              # the next backend tries; the reason is kept
            log({"backend": name, "model": model_of(name, model), "ok": False, "secs": round(time.time() - t, 1), "chars_in": size,
                 "why": f"{type(e).__name__}: {str(e)[:300]}"})
            print(f"[relay] {name} failed: {type(e).__name__}: {str(e)[:160]}", flush=True)
    return None, None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):                              # the jsonl log is the record; keep stderr quiet
        pass

    def send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        key = os.environ.get("RELAY_KEY", "")
        if not key or self.headers.get("authorization", "") != "Bearer " + key:
            return self.send(401, {"error": "a RELAY_KEY bearer token is required"})
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self.send(404, {"error": "only /v1/chat/completions"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        except ValueError:
            return self.send(400, {"error": "the body is not JSON"})
        messages, model = body.get("messages") or [], str(body.get("model") or "claude-sonnet")
        # The kit's socket gives up after 60 s without a byte (agent_kit.Model.complete), and a CLI can take longer
        # (11/23 test: codex did not answer within 60 s). So the headers go out at once and a space every 10 s keeps
        # the line alive; JSON allows the leading whitespace. A failure then arrives as a body without "choices",
        # which the kit logs as a failed model call and retries.
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("connection", "close")
        self.end_headers()
        self.close_connection = True
        result = {}

        def work():
            with ONE_AT_A_TIME:
                result["text"], result["used"] = answer(messages, model)
        t = threading.Thread(target=work, daemon=True)
        t.start()
        try:
            while t.is_alive():
                t.join(10)
                if t.is_alive():
                    self.wfile.write(b" ")
                    self.wfile.flush()
            if result.get("text") is None:
                obj = {"error": "every backend failed; see logs/llm-relay.jsonl"}
            else:
                obj = {"id": f"relay-{int(time.time() * 1000)}", "object": "chat.completion", "model": result["used"],
                       "choices": [{"index": 0, "message": {"role": "assistant", "content": result["text"]},
                                    "finish_reason": "stop"}]}
            self.wfile.write(json.dumps(obj, ensure_ascii=False).encode())
        except (BrokenPipeError, ConnectionResetError):     # the kit gave up first; the answer is logged anyway
            log({"backend": result.get("used"), "ok": False, "why": "the caller hung up before the answer"})


if __name__ == "__main__":
    if not os.environ.get("RELAY_KEY"):
        raise SystemExit("[relay] set RELAY_KEY first (the kit sends it as the bearer token)")
    print(f"[relay] http://127.0.0.1:{PORT}/v1, order {', '.join(order())} (flag relay.order, read per request), "
          f"log {LOG}", flush=True)   # gen3 F
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
