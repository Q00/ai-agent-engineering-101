#!/usr/bin/env python3
"""HQ model router for the store manager (used through the kit's cli_model.py --cmd).

The kit gives a model call 60 s. On this VPS two subscription CLIs are logged in, and each fails in its own way:
  - Claude sonnet writes a long tool in about 30 s, but its safeguards sometimes refuse the kit's ReAct format
    ("API Error: ... safeguards flagged this message ... [reasoning_extraction]"), in about 5 s;
  - Codex answers a short step in about 5 s, but a long tool takes it over 60 s.
So: ask Claude first (35 s cap); when it refuses, fails or runs out of time, ask Codex with what is left of 56 s
(11-25 13:45: Sonnet refuses most kit prompts in ~5 s, so Opus and Sonnet again are tried before Codex;
13:40: a fixed 20 s cap made Codex time out on every long tool, so the manager got empty answers). The prompt arrives
on stdin and the answer goes to stdout, as cli_model.py --cmd expects. Each call is logged to model_router.log.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEADLINE = 56                                             # the kit waits 60 s for a model call
ENV = {**os.environ, "CLAUDE_CONFIG_DIR": os.environ.get("CLAUDE_CONFIG_DIR", "/root/.claude-market"),
       "CODEX_HOME": os.environ.get("CODEX_HOME", "/root/.codex-market"),
       "PATH": "/root/.local/bin:/usr/local/bin:/usr/bin:/bin"}


def claude(text, work, cap, model="sonnet"):
    cmd = ["claude", "-p", "--output-format", "text", "--no-session-persistence", "--disable-slash-commands",
           "--strict-mcp-config", "--setting-sources", "", "--model", model, "--tools", ""]
    r = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=cap, cwd=work, env=ENV)
    out = (r.stdout or "").strip()
    if not out or out.startswith("API Error") or "safeguards flagged" in out[:300]:
        raise RuntimeError("refused" if out else f"empty (exit {r.returncode})")
    return out


def codex(text, work, cap):
    last = Path(work) / "last.txt"
    cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "--color", "never",
           "-C", work, "-o", str(last), "-c", "model_reasoning_effort=low", "-"]
    r = subprocess.run(cmd, input=text + "\n\nAnswer with the message only. Do not run commands or read files.",
                       capture_output=True, text=True, timeout=cap, cwd=work, env=ENV)
    out = (last.read_text(encoding="utf-8") if last.exists() else r.stdout or "").strip()
    if not out:
        raise RuntimeError(f"empty (exit {r.returncode})")
    return out


def main():
    text = sys.stdin.read()
    t0, notes, out, who = time.time(), [], "", "none"
    with tempfile.TemporaryDirectory(prefix="router-") as work:
        tries = (("claude", claude, 35), ("opus", lambda t, w, c: claude(t, w, c, "opus"), 30),
                 ("sonnet-again", claude, 25), ("codex", codex, None))
        for name, fn, cap in tries:
            left = DEADLINE - (time.time() - t0)
            if left < 8:
                notes.append(f"{name} skipped (no time)")
                continue
            cap = min(cap or left, left)
            try:
                out, who = fn(text, work, cap), name
                break
            except subprocess.TimeoutExpired:
                notes.append(f"{name} timeout")
            except Exception as e:
                notes.append(f"{name} {str(e)[:60]}")
    try:
        with open(HERE / "model_router.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%m-%d %H:%M:%S')} {who} {len(text)} in {len(out)} out {time.time() - t0:.1f}s"
                    + (f" ({'; '.join(notes)})" if notes else "") + "\n")
    except OSError:
        pass
    sys.stdout.write(out)


if __name__ == "__main__":
    main()
