#!/usr/bin/env python3
"""The web app's Claude channel (2026-12-14). Runs as root (kiro-claude-bridge.service).

The page saves a question with miniapp.save("claude_in", {id, conv, text, shop_chat, attach}); only the page can
save (the kit checks its page token), and the page sits behind the app's access code, so only the owner reaches this.
The bridge sees the new id, runs Claude Code as the Linux user kiroai (no sudo, cannot read /home/agent or the
token file) through systemd-run with the owner's subscription token from /etc/kiro-claude/token.env, and writes
the conversation to A/app-data/view_claude.json (owner agent), which the page reads with miniapp.load.

Fences: Opus, read-only tools scoped to /home/kiroai/work (Read, Grep, Glob; tested 12/14 13:40: paths outside
are denied), --max-turns 6, at most CAP calls a KST day, one call at a time, --resume per conversation. Claude never
talks to the shop: its text comes back to the page, and only the owner's [가게에 전달] sends it.
"""
import json
import os
import pwd
import re
import subprocess
import time
from pathlib import Path

A = Path("/home/agent/round4/submissions/26510118/round-4")
INBOX = A / "app-data" / "claude_in.json"
VIEW = A / "app-data" / "view_claude.json"
STATE = Path("/var/lib/kiro-claude-bridge")
LOG = STATE / "log.jsonl"            # every owner question and Claude answer
USAGE = STATE / "usage.json"         # {"YYYY-MM-DD": calls}
SESS = STATE / "sessions.json"       # {conv: session_id}
CLAUDE = "/home/kiroai/.local/bin/claude"
ROLE = "/home/kiroai/work/role.md"
CAP, MAX_TURNS, TIMEOUT = 40, 6, 300
ID = re.compile(r"[a-z0-9-]{4,48}")
ALLOW = ["Read(//home/kiroai/work/**)", "Grep(//home/kiroai/work/**)", "Glob(//home/kiroai/work/**)"]
DENY = ["Bash", "Edit", "Write", "WebFetch", "WebSearch", "NotebookEdit"]
BLOCK = re.compile(r"```(a2ui|shop)\s*\n(.*?)```", re.S)


def jread(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def jwrite(p, obj, who=None):
    p = Path(p)
    tmp = p.with_name("." + p.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    if who:
        pw = pwd.getpwnam(who)
        os.chown(tmp, pw.pw_uid, pw.pw_gid)
        os.chmod(tmp, 0o640)
    os.replace(tmp, p)


def today():
    return time.strftime("%Y-%m-%d", time.localtime())          # the VM runs in KST


def log_lines(n=80):
    try:
        lines = LOG.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def append(rec):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def publish(busy=None):
    usage = jread(USAGE, {})
    jwrite(VIEW, {"day": today(), "used": usage.get(today(), 0), "cap": CAP, "busy": busy, "model": "opus",
                  "max_turns": MAX_TURNS, "updated": int(time.time()), "messages": log_lines()}, who="agent")


def split_blocks(text):
    """Claude's answer without its ```a2ui / ```shop blocks, the parsed A2UI messages and the lines for the shop."""
    a2ui, forward, notes = [], [], []
    for kind, body in BLOCK.findall(text or ""):
        if kind == "shop":
            if body.strip():
                forward.append(body.strip()[:1500])
            continue
        try:
            m = json.loads(body)
            a2ui.extend(m if isinstance(m, list) else [m])
        except ValueError:
            notes.append("(카드 JSON을 읽지 못해 그리지 않았습니다)")
    clean = BLOCK.sub("", text or "").strip()
    if notes:
        clean = (clean + "\n" + "\n".join(notes)).strip()
    return clean, a2ui[:20], forward[:3]


def prompt_of(q):
    parts = [str(q.get("text") or "").strip()[:4000]]
    chat = q.get("shop_chat") or []
    if isinstance(chat, list) and chat:
        lines = []
        for m in chat[-8:]:
            if isinstance(m, dict):
                lines.append(f"- {str(m.get('who'))[:20]}: {str(m.get('text') or '')[:500]}")
        parts.append("[웹앱 대화창의 최근 가게 대화, 참고용]\n" + "\n".join(lines))
    att = q.get("attach")
    if isinstance(att, dict) and att.get("data") is not None:
        parts.append(f"[주인이 첨부한 {str(att.get('label') or att.get('kind'))[:40]}]\n"
                     + json.dumps(att.get("data"), ensure_ascii=False)[:3000])
    return "\n\n".join(parts)


def run_claude(prompt, session):
    cmd = ["systemd-run", "--quiet", "--pipe", "--wait", "--collect", "-p", "User=kiroai",
           "-p", "WorkingDirectory=/home/kiroai/work", "-p", "EnvironmentFile=/etc/kiro-claude/token.env",
           "-p", f"RuntimeMaxSec={TIMEOUT}", "-E", "HOME=/home/kiroai", "-E", "DISABLE_UPDATES=1",
           CLAUDE, "-p", "--model", "opus", "--output-format", "json", "--max-turns", str(MAX_TURNS),
           "--permission-mode", "dontAsk", "--append-system-prompt-file", ROLE,
           "--allowedTools", *ALLOW, "--disallowedTools", *DENY]
    if session:
        cmd += ["--resume", session]
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT + 30)
    out = (p.stdout or "").strip()
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line), p.returncode, ""
            except ValueError:
                pass
    try:
        return json.loads(out), p.returncode, ""
    except ValueError:
        return None, p.returncode, ((p.stderr or "") + out)[-300:]


def handle(q):
    qid, conv = str(q.get("id") or ""), str(q.get("conv") or "")
    text = str(q.get("text") or "").strip()
    if not ID.fullmatch(qid) or not ID.fullmatch(conv) or not text:
        return
    now = int(time.time())
    att = q.get("attach") if isinstance(q.get("attach"), dict) else None
    append({"id": qid, "conv": conv, "role": "owner", "text": text[:4000], "ts": now,
            "attach": {"kind": att.get("kind"), "label": att.get("label")} if att else None})
    usage = jread(USAGE, {})
    if usage.get(today(), 0) >= CAP:
        append({"id": qid + "-r", "reply_to": qid, "conv": conv, "role": "system", "ts": int(time.time()),
                "text": f"오늘 Claude 호출 {CAP}번을 다 써서 보내지 않았습니다. 내일 다시 열립니다."})
        publish()
        return
    publish(busy=qid)
    usage[today()] = usage.get(today(), 0) + 1
    jwrite(USAGE, usage)
    sessions = jread(SESS, {})
    t0 = time.time()
    try:
        res, rc, err = run_claude(prompt_of(q), sessions.get(conv))
    except subprocess.TimeoutExpired:
        res, rc, err = None, -1, "시간 초과"
    took = round(time.time() - t0, 1)
    if not isinstance(res, dict):
        append({"id": qid + "-r", "reply_to": qid, "conv": conv, "role": "system", "ts": int(time.time()),
                "text": f"Claude를 부르지 못했습니다(코드 {rc}). {err[:200]}".strip()})
        publish()
        return
    if res.get("session_id"):
        sessions[conv] = res["session_id"]
        jwrite(SESS, sessions)
    clean, a2ui, forward = split_blocks(str(res.get("result") or ""))
    if res.get("is_error") and not clean:
        clean = f"(Claude 응답 오류: {res.get('subtype')})"
    if res.get("subtype") == "error_max_turns":
        clean = (clean + "\n(정해 둔 턴 수에 닿아 답을 끝내지 못했습니다. 질문을 좁혀 다시 물어 주세요.)").strip()
    append({"id": qid + "-r", "reply_to": qid, "conv": conv, "role": "claude", "text": clean[:8000], "a2ui": a2ui,
            "forward": forward, "ts": int(time.time()), "turns": res.get("num_turns"), "secs": took,
            "denied": len(res.get("permission_denials") or []), "cost_est_usd": res.get("total_cost_usd")})
    publish()


def main():
    STATE.mkdir(mode=0o700, exist_ok=True)
    state = jread(STATE / "seen.json", {"id": None})
    publish()
    last_mtime, last_pub = 0.0, time.time()
    while True:
        try:
            m = INBOX.stat().st_mtime
        except OSError:
            m = 0.0
        if m and m != last_mtime:
            last_mtime = m
            q = jread(INBOX, None)
            if isinstance(q, dict) and q.get("id") and q.get("id") != state.get("id"):
                state["id"] = q["id"]
                jwrite(STATE / "seen.json", state)
                try:
                    handle(q)
                except Exception as e:        # keep serving; say what broke
                    append({"id": str(q.get("id")) + "-r", "reply_to": q.get("id"), "conv": q.get("conv"), "role": "system",
                            "ts": int(time.time()), "text": f"다리 오류: {type(e).__name__}"})
                    publish()
        if time.time() - last_pub > 60:          # the day's count resets at midnight; keep the view fresh
            publish()
            last_pub = time.time()
        time.sleep(1.0)


if __name__ == "__main__":
    main()
