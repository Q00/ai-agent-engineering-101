"""One model call through the Claude Code CLI, on the Claude account this machine is logged in with.

Adapted from the week-08 Codex transport (codex_backend.py): the CLI is only a transport. Every built-in tool is off
(--tools ""), no MCP server loads, no session is saved, and the call runs in an empty directory so no CLAUDE.md is
read. The system prompt replaces Claude Code's own.
"""
import glob
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HAIKU = os.environ.get("R4_HAIKU", "claude-haiku-5-5")
OPUS = os.environ.get("R4_OPUS", "claude-opus-5-5")
SONNET = os.environ.get("R4_SONNET", "claude-sonnet-5-5")

# variables a parent Claude Code session sets; a child CLI that inherits them thinks it is nested
SCRUB_PREFIXES = ("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_AGENT_SDK", "CLAUDE_PID", "CLAUDE_EFFORT", "AI_AGENT")


class ModelError(RuntimeError):
    kind = "error"


class Refused(ModelError):
    """The model (or its safeguards) declined; another model may answer."""
    kind = "refused"


class RateLimited(ModelError):
    kind = "rate_limited"


class Timeout(ModelError):
    kind = "timeout"


def find_binary():
    """CLAUDE_BIN, then `claude` on PATH (run_round4.sh puts a pinned copy in the conda env), then the newest
    VS Code extension's bundled binary."""
    if os.environ.get("CLAUDE_BIN"):
        return os.environ["CLAUDE_BIN"]
    found = shutil.which("claude")
    if found:
        return found
    cands = sorted(glob.glob(os.path.expanduser(
        "~/.vscode-server/extensions/anthropic.claude-code-*/resources/native-binary/claude")))
    if cands:
        return cands[-1]
    raise ModelError("Claude Code CLI not found; set CLAUDE_BIN")


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith(SCRUB_PREFIXES)}


def classify(d, stderr=""):
    """The error class for a CLI result that failed."""
    msg = str(d.get("result") or stderr or "")
    low = msg.lower()
    if d.get("stop_reason") == "refusal" or "safeguards" in low or "refus" in low:
        return Refused(msg[:300])
    if d.get("api_error_status") == 429 or "rate limit" in low or "usage limit" in low or "429" in low:
        return RateLimited(msg[:300])
    return ModelError(msg[:300] or "the CLI reported an error")


def call(model, system, prompt, timeout=90, effort=None, session_id=None, resume=None, workdir=None,
         runner=subprocess.run):
    """Returns {text, model, ms, cost_usd, usage, session_id}. Raises Refused, RateLimited, Timeout or ModelError.

    Without a session the call leaves nothing behind. With session_id (a new session) or resume (an earlier one) the
    CLI keeps the conversation, so the next call sends only what is new and reads the rest from the prompt cache; the
    session files go under the CLI's project folder for `workdir`, which must stay the same across the session."""
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="r4-claude-") as tmp:
        sysf = Path(tmp) / "system.txt"
        sysf.write_text(system, encoding="utf-8")
        work = Path(workdir) if workdir else Path(tmp) / "work"
        work.mkdir(parents=True, exist_ok=True)
        argv = [find_binary(), "-p", "--model", model, "--tools", "", "--strict-mcp-config",
                "--system-prompt-file", str(sysf), "--output-format", "json"]
        if resume:
            argv += ["--resume", resume]
        elif session_id:
            argv += ["--session-id", session_id]
        else:
            argv += ["--no-session-persistence"]
        if effort:
            argv += ["--effort", effort]
        try:
            p = runner(argv, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=work,
                       env=clean_env(), encoding="utf-8")
        except subprocess.TimeoutExpired:
            raise Timeout(f"{model} did not answer within {timeout:.0f} s")
    out = (p.stdout or "").strip()
    try:
        d = json.loads(out.splitlines()[-1]) if out else {}
    except ValueError:
        d = {}
    if not d:
        raise ModelError(f"no JSON result from the CLI (exit {p.returncode}): {(p.stderr or out)[-300:]}")
    if d.get("is_error") or d.get("stop_reason") == "refusal" or p.returncode:
        raise classify(d, p.stderr)
    return {"text": d.get("result") or "", "model": model, "ms": int((time.time() - t0) * 1000),
            "cost_usd": d.get("total_cost_usd"), "usage": d.get("usage") or {}, "session_id": d.get("session_id")}
