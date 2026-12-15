#!/usr/bin/env python3
"""Push alerts to the user's phone through ntfy, with dedupe and a rate limit; and capture the kit's app links.

    python ops/notify.py send --title T --body B [--priority high] [--key K] [--repeat 3600] [--tags a,b] [--dry-run]
    python ops/notify.py test                       one test push (says whether the topic file was found)
    <kit stdout> | python ops/notify.py applinks --links-file ~/.config/ai-agent-market/r4_app_links.key \
        [--state-dir ~/.local/state/r4-ops/<folder>-<hash>] [--console-log DIR/logs/kit-console.log] [--no-push] [--dry-run]

The topic comes from ~/.config/ai-agent-market/ntfy_topic.key (or ntfy_topic); it is never printed or logged.
Pushes go to https://ntfy.sh (R4_NTFY_SERVER overrides). R4_NOTIFY_DRY_RUN=1 prints instead of sending.
State (dedupe keys, rate counters, a redacted send log) lives in ~/.local/state/r4-ops/ (R4_NOTIFY_STATE overrides).

applinks passes every line of the kit's output through to stdout unchanged. The "[app] open <url>" lines carry the mini
app's access code (?k=...); the kit prints them and never logs them. They are saved to --links-file (mode 600, a .key
name so forged tools cannot open it), each new https link is pushed once, and the link without its code goes to
--state-dir/app_url.txt for watch.py. --console-log keeps the lines the kit does not log itself (tracebacks, exit
messages) with every access code replaced by <redacted>.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

CFG = Path.home() / ".config" / "ai-agent-market"
SERVER = os.environ.get("R4_NTFY_SERVER", "https://ntfy.sh").rstrip("/")
STATE = Path(os.environ.get("R4_NOTIFY_STATE") or Path.home() / ".local" / "state" / "r4-ops" / "notify.json")
MAX_PER_HOUR = int(os.environ.get("R4_NOTIFY_MAX_PER_HOUR", "20"))
DEFAULT_REPEAT = 6 * 3600
PRIORITY = {"min": 1, "low": 2, "default": 3, "high": 4, "urgent": 5, "max": 5}
SECRET_QUERY = re.compile(r"([?&](?:k|key|code|token)=)[^&\s\"']+", re.I)
APP_LINE = re.compile(r"^\[app\] open (\S+)")
KIT_LOG_LINE = re.compile(r"^\d\d:\d\d:\d\d ")      # market_kit.log() lines: the kit already writes these to its log
CONSOLE_MAX = 5_000_000


def redact(text):
    """Replace access codes and tokens in URLs with <redacted>."""
    return SECRET_QUERY.sub(r"\1<redacted>", str(text))


def topic_file():
    env = os.environ.get("R4_NTFY_TOPIC_FILE")
    if env:
        return Path(env)
    for name in ("ntfy_topic.key", "ntfy_topic"):
        if (CFG / name).is_file():
            return CFG / name
    return None


def read_topic():
    f = topic_file()
    try:
        return f.read_text(encoding="utf-8").strip() if f else ""
    except OSError:
        return ""


@contextmanager
def locked_state(path=None):
    """The notify state, locked across processes (watch.py and the app-link capture may send at once)."""
    path = Path(path or STATE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        yield state
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)


def log_line(text, path=None):
    p = Path(path or STATE).with_name("notify.log")
    try:
        if p.exists() and p.stat().st_size > 2_000_000:
            os.replace(p, p.with_suffix(".log.1"))
        with open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + redact(text).replace("\n", " / ") + "\n")
    except OSError:
        pass


def post(topic, title, body, priority, tags=None, click=None, timeout=20):
    msg = {"topic": topic, "title": title[:200], "message": body[:3500], "priority": priority}
    if tags:
        msg["tags"] = [t for t in tags if t][:5]
    if click:
        msg["click"] = click
    req = urllib.request.Request(SERVER, data=json.dumps(msg, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers={"content-type": "application/json", "user-agent": "r4-ops-notify"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return 200 <= r.status < 300


def send(title, body="", priority="default", key=None, repeat=None, tags=None, click=None, dry_run=None,
         state_path=None):
    """Push one alert. Returns sent | dry-run | duplicate | rate-limited | no-topic | error: ...

    key: alerts with the same key are sent at most once per `repeat` seconds (default 6 h).
    The rate limit (R4_NOTIFY_MAX_PER_HOUR, default 20) lets priority >= high through up to twice that;
    what it holds back is counted and mentioned in the next push."""
    prio = PRIORITY.get(str(priority), None) or (int(priority) if str(priority).isdigit() else 3)
    prio = max(1, min(5, prio))
    if dry_run is None:
        dry_run = os.environ.get("R4_NOTIFY_DRY_RUN") == "1"
    now = time.time()
    with locked_state(state_path) as st:
        keys, sent_at = st.setdefault("keys", {}), [t for t in st.get("sent_at", []) if now - t < 3600]
        st["sent_at"] = sent_at
        if key and now - keys.get(key, 0) < (DEFAULT_REPEAT if repeat is None else repeat):
            return "duplicate"
        limit = MAX_PER_HOUR * (2 if prio >= 4 else 1)
        if len(sent_at) >= limit:
            st["held"] = st.get("held", 0) + 1
            log_line(f"held (rate limit): {title} | {body}", state_path)
            return "rate-limited"
        held = st.get("held", 0)
        if held:
            body = f"{body}\n(한도 때문에 보내지 못한 알림 {held}건: python ops/status.py 로 확인)"
        if dry_run:
            print(f"[notify dry-run] p{prio} {title} | {redact(body)}", flush=True)
            result = "dry-run"
        else:
            topic = read_topic()
            if not topic:
                log_line(f"no topic file: {title} | {body}", state_path)
                return "no-topic"
            try:
                result = "sent" if post(topic, title, body, prio, tags, click) else "error: ntfy refused"
            except (urllib.error.URLError, OSError, ValueError) as e:
                result = f"error: {type(e).__name__}"
        if result in ("sent", "dry-run"):
            sent_at.append(now)
            st["held"] = 0
            if key:
                keys[key] = now
                if len(keys) > 500:                    # forget the oldest keys
                    for k in sorted(keys, key=keys.get)[:len(keys) - 400]:
                        keys.pop(k, None)
        log_line(f"{result}: p{prio} {title} | {body}", state_path)
        return result


# --- app links from the kit's stdout

def save_link(links_file, url):
    """Add url to the links file (mode 600); returns True when it was not there yet."""
    links_file = Path(links_file).expanduser()
    links_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        lines = links_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    if any(line.split("\t")[-1] == url for line in lines):
        return False
    lines = (lines + [time.strftime("%Y-%m-%d %H:%M:%S") + "\t" + url])[-20:]
    tmp = links_file.with_name(links_file.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, links_file)
    return True


class Console:
    """The kit's own console lines (not its log lines), access codes redacted, size-capped."""

    def __init__(self, path):
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, line):
        if not self.path or KIT_LOG_LINE.match(line) or not line.strip():
            return
        try:
            if self.path.exists() and self.path.stat().st_size > CONSOLE_MAX:
                os.replace(self.path, self.path.with_name(self.path.name + ".1"))
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + redact(line.rstrip("\n")) + "\n")
        except OSError:
            pass


def applinks(a):
    signal.signal(signal.SIGINT, signal.SIG_IGN)      # Ctrl-C stops the kit; this keeps reading until its output ends
    console = Console(a.console_log)
    state_dir = Path(a.state_dir) if a.state_dir else None
    out = sys.stdout.buffer
    for raw in sys.stdin.buffer:
        try:
            out.write(raw)
            out.flush()
        except (OSError, ValueError):
            pass
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        try:
            console.write(line)
            m = APP_LINE.match(line)
            if not m:
                continue
            url = m.group(1)
            new = save_link(a.links_file, url)
            if not url.startswith("https://"):
                continue
            if state_dir:
                state_dir.mkdir(parents=True, exist_ok=True)
                (state_dir / "app_url.txt").write_text(url.split("?", 1)[0] + "\n", encoding="utf-8")
            if new and not a.no_push:
                r = send(f"{a.label}미니앱 새 링크", f"{url}\n휴대폰에서 열고 홈 화면에 추가하세요. 접속 코드가 들어 있으니 "
                         "다른 사람에게 보내지 마세요.", priority="high",
                         key="applink:" + hashlib.sha256(url.encode()).hexdigest()[:16], repeat=30 * 86400,
                         tags=["link"], dry_run=a.dry_run or None)
                print(f"[ops] app link saved to {a.links_file} and pushed ({r})", flush=True)
            elif new:
                print(f"[ops] app link saved to {a.links_file}", flush=True)
        except Exception as e:                          # nothing here may stop the kit's output
            try:
                print(f"[ops] applinks: {type(e).__name__}: {redact(e)}", flush=True)
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("send")
    s.add_argument("--title", required=True)
    s.add_argument("--body", default="")
    s.add_argument("--priority", default="default")
    s.add_argument("--key")
    s.add_argument("--repeat", type=int)
    s.add_argument("--tags", default="")
    s.add_argument("--click")
    s.add_argument("--dry-run", action="store_true")
    t = sub.add_parser("test")
    t.add_argument("--dry-run", action="store_true")
    a2 = sub.add_parser("applinks")
    a2.add_argument("--links-file", default=str(CFG / "r4_app_links.key"))
    a2.add_argument("--state-dir")
    a2.add_argument("--console-log")
    a2.add_argument("--label", default="")
    a2.add_argument("--no-push", action="store_true")
    a2.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "send":
        print(send(a.title, a.body, a.priority, a.key, a.repeat, a.tags.split(",") if a.tags else None, a.click,
                   a.dry_run or None))
    elif a.cmd == "test":
        f = topic_file()
        print(f"topic file: {f.name if f else 'none found in ' + str(CFG)}")
        print(send("R4 알림 시험", "ops/notify.py test: 이 알림이 보이면 휴대폰 알림이 정상입니다.", "default",
                   dry_run=a.dry_run or None))
    else:
        applinks(a)


if __name__ == "__main__":
    main()
