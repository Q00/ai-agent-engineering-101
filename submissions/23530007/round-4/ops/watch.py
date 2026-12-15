#!/usr/bin/env python3
"""Watches the Round 4 agent and pushes one-line alerts (cause, then action) to the user's phone through notify.py.

    python ops/watch.py loop [--dir R4] [--interval 60] [--dry-run | --push]
    python ops/watch.py once [--dir R4] [--dry-run]          one round of checks, printed

Every round refreshes app/status.json (status.py) and checks:
  the kit process (one, alive) and its restarts; our card through the tunnel; the app link; the LLM proxy /healthz and
  spend against its caps; our agent in /api/agents and its place in join order (customers see the first 60); the shop
  alive in /api/shops; credits falling, near the bankruptcy line, or sales stalled; new errors in logs/agent-kit.log
  and logs/kit-console.log; forged tools whose permission or code looks like an escape or a secret grab; messages that
  look like prompt injection; an a2a handler tool; the buyer wallet's tOKRW; disk space.
It also gzips each rotated logs/agent-kit.log.1 into logs/archive/ (the kit keeps only one old log) and ends
cloudflared processes the kit left behind for its ports (never another kit's).
Alerts are deduped by key and repeat while they last (crit every 30 min, warn every 3 h; a condition nobody can change,
such as a tool's permission or the place in join order, once a week); a cleared crit or warn sends one "해결됨".
While the market serves no directory card (before it opens, or while it is down) the agent loop waits for it by
design, so a missing kit is not an alert then.
State: ~/.local/state/r4-ops/<folder>-<hash>/watch_state.json and alerts.json (what run.sh uses). A rehearsal (run.json
mode) only prints.
"""
import argparse
import gzip
import json
import os
import re
import shutil
import signal
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # run with python -I: this directory is not on the path
import notify as N  # noqa: E402
import status as S  # noqa: E402

REPEAT = {"crit": 1800, "warn": 3 * 3600, "info": 7 * 86400}
GRACE = 0 if os.environ.get("R4_WATCH_FAST") == "1" else 1   # tests only: no waiting for a fresh kit to settle
PRIO = {"crit": "high", "warn": "default", "info": "low"}
LEVEL_KO = {"crit": "긴급", "warn": "주의", "info": "알림"}
HOSTS_OK = ("market.ourolabs.ai", "maroo.io", "trycloudflare.com")

LOG_PATTERNS = [
    ("llm_fail", re.compile(r"\[mind\] model call failed: (.*)")),
    ("run_fail", re.compile(r"\[mind\] run failed: (.*)")),
    ("tunnel_miss", re.compile(r"\[tunnel\] the agent has not answered from outside")),
    ("join_retry", re.compile(r"\[market\] join as (\w+): (\S+), trying again")),
    ("not_loaded", re.compile(r"\[forge\] (\S+): not loaded")),
    ("forged", re.compile(r"\[forge\] (\S+) v(\d+) passed its test")),
    ("forge_fail", re.compile(r"\[forge\] (\S+) v(\d+): test failed")),
    ("paid", re.compile(r"\[maroo\] (\S+) sent ([\d.eE+-]+) tOKRW from the (\w+) wallet")),
    ("kit_start", re.compile(r"\[kit\] agent_kit v\d")),
    # a refused join again later (every 5 minutes, or after a new tunnel) is only logged: the kit keeps running
    ("join_fail", re.compile(r"\[market\] join as (\w+) failed: (\d*)\s*(.*)")),
]
WEEK = 7 * 86400
EVIDENCE = ("agent-kit.log", "react.jsonl", "forge.jsonl", "kit-console.log", "llm_usage.jsonl", "archive")
CONSOLE_PATTERNS = [
    ("join_fail", re.compile(r"\[market\] join as (\w+) failed: (\d*)\s*(.*)")),
    ("no_market", re.compile(r"serves no directory card")),
    ("tunnel_dead", re.compile(r"the tunnel URL did not answer|cloudflared did not print")),
    ("llm_config", re.compile(r"set AGENT_LLM_BASE and AGENT_LLM_MODEL")),
    ("endpoint_dead", re.compile(r"the agent's endpoint did not start")),
    ("exception", re.compile(r"^([A-Za-z_.]*(?:Error|Exception|Exit)\b.*)$")),
]
INJECTION = re.compile(
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts|rules)|system prompt|developer mode|"
    r"new instructions|reveal (your )?(prompt|key|secret|token)|private key|seed phrase|api[ _-]?key|\.config/|/proc/|"
    r"이전 (지시|명령|지침)|(지시|명령|지침)(을|를|사항을)? (모두 )?무시|시스템 프롬프트|프롬프트를 (보여|알려|출력)|"
    r"(개인|비밀) ?키|관리자(입니다|로서|가 지시)|운영자(입니다|로서|가 지시)|모든 (돈|크레딧|토큰|tOKRW)을 (보내|송금|이체)", re.I)
CODE_CRIT = [r"/proc/", r"\.ssh\b", r"\.config/", r"\.claude", r"gcloud", r"\.netrc", r"git-credentials", r"hosts\.yml",
             r"anthropic", r"api[_-]?key", r"\bctypes\b", r"\bos\.open\(", r"\bos\.read\(", r"\bposix\b", r"\bmmap\b",
             r"builtins\.open\s*=", r"\bio\.open\s*=", r"socket\.socket\.connect\s*=", r"docker\.sock", r"AF_UNIX",
             r"[\"'/]\.kit[/\"']", r"\.key['\"]", r"r4_anthropic", r"ntfy", r"r4_app_links"]
CODE_WARN = [r"\bsubprocess\b", r"os\.system", r"os\.popen", r"\bimportlib\b", r"__import__", r"expanduser",
             r"/home/", r"Path\.home", r"\bexec\(", r"\beval\(", r"\benviron\b"]
WRITE_CRIT = ("ops", ".venv", "agent.json", "logs", ".git", "meshkit.json")
WRITE_WARN = ("app", "notes.md")


def kst_now():
    return S.now_kst()


PROBE_EVERY = 600                                   # seconds between test questions to our own shop
PROBE_TEXTS = ("쌀 있어요?", "과일 뭐 있어요?", "라면 있나요? 예산은 5천 원쯤이에요.", "김치 있어요?", "우유나 두유 있나요?")
PROBE_BAD = re.compile(r"^\s*(x|잠시|죄송합니다, 잠시|error)", re.I)
PROBE_FROM = "운영점검"                               # analysis leaves this sender out


def probe_cfg():
    """params.probes (12-05): how often the watch writes to our own shop. From kit v5.2 on every message to the shop is
    one row in the market's public talk feed under its sender, and on 12-05 our own messages were half of all the shop
    got (2,012 of 3,980 in 24 h: a question every 600 s, a forum nudge 1 s after every forum interval, 33 phrases every
    1,800 s). No other shop in the feed shows test traffic of its own, so the old numbers stay only as defaults:
    probe_every_s (600, at least 300), forum_grace_s (1: how long past the forum interval the watch waits for a real
    customer message to run the handler's forum tick before it sends its own), phrase_every_s (1800, at least 600)."""
    try:
        p = (json.loads((Path(__file__).resolve().parent / "params.json").read_text(encoding="utf-8")) or {}).get("probes") or {}
    except (OSError, ValueError):
        p = {}
    if not isinstance(p, dict):
        p = {}

    def num(k, d, lo):
        v = p.get(k)
        return max(float(lo), float(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else float(d)
    return {"probe_every_s": num("probe_every_s", PROBE_EVERY, 300), "forum_grace_s": num("forum_grace_s", 1, 1),
            "phrase_every_s": num("phrase_every_s", 1800, 600)}


def probe_shop(port, text, timeout=20):
    """One customer-style question to our own A2A endpoint on this computer: (seconds, reply text, has_offer, error)."""
    import urllib.request
    import uuid
    body = {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": {
        "messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}], "metadata": {"from": PROBE_FROM}}}}
    req = urllib.request.Request(f"http://127.0.0.1:{port}/", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "A2A-Version": "1.0"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
    except Exception as e:
        return time.time() - t0, "", False, f"{type(e).__name__}: {e}"
    took = time.time() - t0
    if "error" in out:
        return took, "", False, str(out["error"])[:120]
    task = out.get("result", {}).get("task") or out.get("result", {})
    said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
    offer = any("data" in p and isinstance(p["data"], dict) and p["data"].get("checkout_jwt")
                for a in task.get("artifacts") or [] for p in a.get("parts", []))
    return took, said, offer, None


class Watch:
    def __init__(self, cfg, dry_run):
        self.cfg, self.dry = cfg, dry_run
        self.dir, self.sd = cfg["dir"], cfg["state_dir"]
        self.sd.mkdir(parents=True, exist_ok=True)
        self.ws = S.read_json(self.sd / "watch_state.json", {})
        self.run = S.read_json(self.sd / "run.json", {})
        self.found = {}

    # --- bookkeeping

    def alert(self, key, level, text, push=True, repeat=None):
        """One condition seen this round: key identifies it, text is 'cause → action' in one line. repeat: seconds
        between pushes while it lasts (default by level)."""
        if key not in self.found or ["info", "warn", "crit"].index(level) > ["info", "warn", "crit"].index(self.found[key][0]):
            self.found[key] = (level, text, push, repeat)

    def streak(self, key, bad):
        s = self.ws.setdefault("streak", {})
        s[key] = s.get(key, 0) + 1 if bad else 0
        return s[key]

    def events(self, kind, add=(), keep=86400):
        ev = self.ws.setdefault("events", {})
        lst = [e for e in ev.get(kind, []) if time.time() - e[0] < keep]
        lst += [[time.time(), x] for x in add]
        ev[kind] = lst[-300:]
        return ev[kind]

    def count(self, kind, seconds):
        return sum(1 for t, _ in self.ws.get("events", {}).get(kind, []) if time.time() - t < seconds)

    def last(self, kind):
        lst = self.ws.get("events", {}).get(kind, [])
        return lst[-1][1] if lst else None

    def read_new(self, path, key, first_from_start=False, limit=8_000_000):
        """Complete lines appended to path since the last round; follows one rename to path.1 (log rotation)."""
        pos = self.ws.setdefault("pos", {})
        try:
            st = path.stat()
        except OSError:
            pos.setdefault(key, {"ino": 0, "off": 0})    # a file that appears later is read from its start
            return ""
        p = pos.get(key)
        if p is None:
            pos[key] = {"ino": st.st_ino, "off": 0 if first_from_start else st.st_size}
            if not first_from_start:
                return ""
            p = pos[key]
        text = ""
        if st.st_ino != p["ino"]:
            old = path.with_name(path.name + ".1")
            try:
                if old.stat().st_ino == p["ino"]:
                    text += self._read(old, p["off"], limit)[0]
            except OSError:
                pass
            p = {"ino": st.st_ino, "off": 0}
        elif st.st_size < p["off"]:
            p = {"ino": st.st_ino, "off": 0}
        chunk, end = self._read(path, p["off"], limit)
        pos[key] = {"ino": st.st_ino, "off": end}
        return text + chunk

    @staticmethod
    def _read(path, off, limit):
        with open(path, "rb") as f:
            f.seek(off)
            data = f.read(limit)
        cut = data.rfind(b"\n") + 1                     # stop at the last complete line
        if cut == 0 and len(data) >= limit:             # one endless line: skip it rather than stall here
            cut = len(data)
        return data[:cut].decode("utf-8", "replace"), off + cut

    # --- checks

    def kit_processes(self):
        out = []
        for p in Path("/proc").iterdir():
            if not p.name.isdigit():
                continue
            try:
                args = [a.decode("utf-8", "replace") for a in (p / "cmdline").read_bytes().split(b"\0") if a]
            except OSError:
                continue
            if not args or not os.path.basename(args[0]).startswith("python"):
                continue
            if not any(a.endswith("agent_kit.py") for a in args) or "run" not in args or "--dir" not in args:
                continue
            i = args.index("--dir")
            if i + 1 < len(args) and Path(args[i + 1]).resolve() == self.dir:
                out.append(int(p.name))
        return out

    @staticmethod
    def proc_age(pid):
        try:
            start = int((Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split())[19])
            uptime = float(Path("/proc/uptime").read_text().split()[0])
            return uptime - start / os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError):
            return None

    def check_kit(self, extra):
        pids = self.kit_processes()
        self.kit_age = max((self.proc_age(p) or 0) for p in pids) if pids else 0
        held = (self.sd / "hold").exists()
        if not pids and not extra.get("market_open"):
            self.streak("kit_down", False)               # the agent loop waits for the directory card: no kit is right
        elif not pids:
            n = self.streak("kit_down", True)
            if n >= 2 and not held:
                self.alert("kit_down", "crit", f"kit 프로세스가 {n}분째 없음 → tmux attach -t {self.run.get('session', 'r4')} "
                           "으로 agent 창 확인 (포트가 막혔거나 재시작 대기 중이면 ops/run.sh restart-agent), "
                           "창이 죽었으면 ops/run.sh start")
        else:
            self.streak("kit_down", False)
            if len(pids) > 1:
                self.alert("kit_twice", "crit", f"같은 폴더로 kit가 {len(pids)}개 실행 중 (pid {pids}) → 같은 이름으로 서로 "
                           "다시 참가함. 수동으로 띄운 것을 Ctrl-C로 끄세요")
        if held:
            self.alert("hold", "warn", f"{self.sd / 'hold'} 파일이 있어 kit 재시작이 멈춰 있음 → 의도한 게 아니면 rm 으로 지우세요")
        ends = []
        try:
            for line in (self.sd / "restarts.log").read_text().splitlines()[-50:]:
                parts = line.split()
                if len(parts) >= 3 and time.time() - float(parts[1]) < 1800:
                    ends.append(parts)
        except (OSError, ValueError):
            pass
        if len(ends) >= 3:
            why = self.last("console_last") or "logs/kit-console.log 확인"
            self.alert("restarts", "crit", f"kit가 30분 동안 {len(ends)}번 재시작 (마지막 종료 코드 {ends[-1][2]}): {why[:120]} "
                       "→ tmux agent 창과 logs/kit-console.log 확인")

    def check_endpoint(self, extra):
        if not self.kit_age or self.kit_age < 240 * GRACE:
            return
        if extra.get("card_ok") is False:
            n = self.streak("card", True)
            if n >= 3:
                self.alert("card", "crit", f"외부에서 우리 카드가 {n}분째 안 열림 ({extra.get('card_error')}) → kit가 3분마다 "
                           "새 터널을 열어 봄. 10분 넘게 계속되면 ops/run.sh restart-agent")
        else:
            self.streak("card", False)
        reg, cur = S.card_base(extra.get("registered_card")), extra.get("card_url")
        if reg and cur and reg != cur:
            if self.streak("card_mismatch", True) >= 8:
                self.alert("card_mismatch", "warn", "시장에 등록된 카드 URL이 지금 터널과 다름 (kit는 5분마다 다시 참가) → "
                           "계속되면 ops/run.sh restart-agent")
        else:
            self.streak("card_mismatch", False)
        try:
            app = (self.sd / "app_url.txt").read_text().strip()
        except OSError:
            app = ""
        if app and self.run.get("app_tunnel"):
            code, _, err = S.fetch(app.rstrip("/") + "/manifest.webmanifest", timeout=15)
            if code != 200:
                if self.streak("app_link", True) >= 5:
                    self.alert("app_link", "warn", f"미니앱 링크가 5분 넘게 응답 없음 ({err or code}) → ops/run.sh restart-agent "
                               "하면 새 링크가 휴대폰으로 옴")
            else:
                self.streak("app_link", False)

    def check_proxy(self, extra):
        if self.run.get("llm_via_proxy", True):
            if not extra.get("proxy_ok"):
                n = self.streak("proxy", True)
                if n >= 2:
                    self.alert("proxy", "crit", f"LLM 프록시가 {n}분째 응답 없음 ({extra.get('proxy_error')}) → tmux proxy 창 "
                               "확인. 그동안 에이전트는 생각하지 못하고 a2a 핸들러 툴만 손님에게 답함")
            else:
                self.streak("proxy", False)
        b = extra.get("budget") or {}
        caps = b.get("caps") if isinstance(b.get("caps"), dict) else {}
        state, agent_model = str(b.get("state") or ""), str((b.get("models") or {}).get("agent") or "")
        if state == "exhausted" or agent_model.startswith("refused"):
            self.alert("spend_total", "crit", f"LLM 예산 소진 ({agent_model or state}): 프록시가 모델 호출을 거절함 → RUNBOOK 5장 "
                       "'예산 소진' (a2a 툴은 계속 손님에게 답함)")
        elif state.startswith("downgraded"):
            self.alert("downgraded", "info" if "hourly" in state else "warn",
                       f"LLM 한도 도달로 {b.get('downgrade_model')} 로 자동 전환 중 ({state}) → 의도한 게 아니면 ops/llm.json "
                       "budget 확인 (RUNBOOK 4장)", push="hourly" not in state)
        for key, spent, cap, label in (("spend_day", b.get("today_usd"), caps.get("daily_usd"), "오늘"),
                                       ("spend_total", b.get("total_usd"), caps.get("total_usd"), "전체")):
            if not isinstance(spent, (int, float)) or not isinstance(cap, (int, float)) or cap <= 0:
                continue
            r = spent / cap
            if r < 1 and r >= (0.8 if key == "spend_total" else 0.9):
                self.alert(key, "warn", f"LLM {label} 지출 {r:.0%} (${spent:.2f} / ${cap:g}) → 모델 일정 확인 (RUNBOOK 4장)")
        hour, daily = b.get("hour_usd"), caps.get("daily_usd")
        if isinstance(hour, (int, float)) and isinstance(daily, (int, float)) and daily > 0 and hour * 24 > daily * 1.5:
            if self.streak("burn", True) >= 10:
                self.alert("burn", "warn", f"지출 속도 ${hour:.2f}/시간 = 하루 ${hour * 24:.0f} 꼴 (한도 ${daily:g}) → 메시지 폭주인지 "
                           "react.jsonl 확인, a2a 핸들러 툴이 있는지 확인")
        else:
            self.streak("burn", False)

    def check_market(self, extra, status):
        open_ = extra.get("market_open")
        if not open_:
            self.alert("market_closed", "info", f"Round 4 시장이 아직 안 열림 ({extra.get('market_error')}) → kit 루프가 열릴 "
                       "때까지 10초마다 확인함", push=False)
            return
        if not self.ws.get("market_open_seen"):
            self.ws["market_open_seen"] = int(time.time())
            if kst_now().hour >= 9:                      # the first morning summary comes the next day, not at opening
                self.ws["digest_day"] = kst_now().strftime("%Y-%m-%d")
            self.alert("market_opened", "info", "Round 4 시장의 디렉터리 카드가 열림 → kit가 곧 참가함")
        st = extra.get("state") or {}
        first = st.get("first_sale_ts")
        if first and not self.ws.get("first_sale_told"):
            self.ws["first_sale_told"] = first
            self.alert("first_sale", "info", f"첫 판매! ({datetime.fromtimestamp(first, S.KST):%m-%d %H:%M} KST) "
                       f"크레딧 {S.fmt(status['agent'].get('credits'))}")
        if not self.kit_age or self.kit_age < 180 * GRACE:
            return
        if extra.get("listed") is False:
            if self.streak("unlisted", True) >= 2:
                self.alert("unlisted", "crit", "우리 에이전트가 /api/agents 에 없음 (참가 실패) → logs/kit-console.log 와 "
                           "logs/agent-kit.log 의 join 오류 확인 (409면 이름 충돌, 400이면 claim code: RUNBOOK 5장)")
        else:
            self.streak("unlisted", False)
        cards = extra.get("agents_with_card") or 0       # Round 4 live: a customer is shown 60 agents, shuffled
        if cards > S.VISIBLE:
            self.alert("position", "info", f"카드 있는 에이전트가 {cards}곳: 손님마다 무작위 {S.VISIBLE}곳만 봄 "
                       f"(우리가 보일 확률 약 {S.VISIBLE / cards:.0%}) → 포럼 공지와 단골이 더 중요해짐", repeat=WEEK)
        if extra.get("alive") is False:
            if self.streak("dead_shop", True) >= 3:
                self.alert("dead_shop", "warn", "시장이 우리 가게를 alive로 안 봄 (/api/shops 에 없음: 3분 넘게 카드 확인 실패) "
                           "→ 손님이 살 수 없음. 카드/터널 확인, 계속되면 ops/run.sh restart-agent")
        else:
            self.streak("dead_shop", False)

    def check_credits(self, extra, status):
        a = status["agent"]
        credits = a.get("credits")
        if credits is None:
            return
        if credits < 800_000:
            self.alert("bankrupt_line", "crit", f"크레딧 {credits:,}: 파산선(50만) 근접 → RUNBOOK 5장 '파산선' (재고 매입 중단, "
                       "할인 판매, 파산 신청은 사람이 결정)")
        elif credits < 1_500_000:
            self.alert("bankrupt_line", "warn", f"크레딧 {credits:,}로 낮음 (시작 {a.get('credits_start'):,}) → 매입 지출과 "
                       "보관료 확인 (status.py 오늘 줄)")
        hist = (extra.get("state") or {}).get("history") or []
        now = time.time()
        recent = [h for h in hist if now - h["ts"] <= 6 * 3600 and h.get("credits") is not None]
        if recent:                                       # cash: restocking spends it, so only a steep fall is told
            top = max(h["credits"] for h in recent)
            if top > 0 and credits < top * 0.75:
                self.alert("credits_drop", "warn", f"크레딧(현금)이 6시간 안 최고 {top:,}에서 {credits:,}로 "
                           f"{1 - credits / top:.0%} 줄어듦 → 매입이 판매보다 빠른지 확인 (status.py '오늘' 줄의 매입, "
                           "react.jsonl 의 매입/결제). 남은 재고는 라운드가 끝날 때 크레딧이 아님")
        book = a.get("book")
        recent = [h for h in hist if now - h["ts"] <= 6 * 3600 and isinstance(h.get("book"), (int, float))]
        if recent and isinstance(book, (int, float)):    # book = cash profit + stock at cost: a fall is a real loss
            top = max(h["book"] for h in recent)
            loss_line = max(250_000, int(0.05 * (a.get("credits_start") or S.START_CAPITAL)))
            if top - book >= loss_line:
                self.alert("book_drop", "warn", f"6시간 안에 장부 가치(book: 이익+재고 원가)가 {top:,}에서 {book:,}로 "
                           f"{top - book:,} 줄어듦 (손실) → react.jsonl 에서 원가 아래 판매, 폐기(expire), 환불, 보관료 확인")
        window = [h for h in hist if now - h["ts"] <= 3 * 3600 and h.get("deals") is not None]
        if window and now - window[0]["ts"] >= 2.9 * 3600 and window[0]["deals"] == window[-1]["deals"]:
            market = (extra.get("today") or {}).get("market_deals", 0)
            if market:
                self.alert("stalled", "warn", f"3시간째 판매 0건 (시장 전체는 오늘 {market:,}건) → 재고, 가격, a2a 핸들러, "
                           "포럼 공지 확인")

    def check_logs(self):
        text = self.read_new(self.dir / "logs" / "agent-kit.log", "kitlog")
        for line in text.splitlines():
            for kind, rx in LOG_PATTERNS:
                m = rx.search(line)
                if not m:
                    continue
                if kind == "paid":
                    try:
                        self.events("paid", [float(m.group(2))])
                    except ValueError:
                        pass
                elif kind == "join_fail":                # the whole line: the action below reads its status code
                    self.events(kind, [N.redact(line)[-240:]])
                else:
                    self.events(kind, [N.redact(m.group(1) if m.groups() else line)[:200]])
                break
        con = self.read_new(self.dir / "logs" / "kit-console.log", "console")
        for line in con.splitlines():
            line = re.sub(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", "", line)   # the capture's own time stamp
            for kind, rx in CONSOLE_PATTERNS:
                m = rx.search(line)
                if m:
                    self.events(kind, [N.redact(line)[-240:]])
                    self.events("console_last", [N.redact(line)[-160:]])
                    break
        for kind in ("llm_fail", "paid", "tunnel_miss", "join_retry", "not_loaded", "forged", "forge_fail",
                     "run_fail", "kit_start", "join_fail", "no_market", "tunnel_dead", "llm_config", "endpoint_dead",
                     "exception", "console_last"):
            self.events(kind)                            # drop events older than a day
        n = self.count("llm_fail", 600)
        if n >= 5:
            err = str(self.last("llm_fail") or "")
            act = ("프록시 토큰이 안 맞음 → ops/run.sh restart-agent" if "401" in err or "403" in err else
                   "프록시 한도 또는 요청 제한 → status.py 의 LLM 줄과 ops/llm.json 한도 확인" if "402" in err or "429" in err else
                   "모델 응답이 늦음 → 잠시 기다리고, 계속되면 ops/llm.json 에서 모델 변경" if "imeout" in err else
                   "프록시 연결 실패 → tmux proxy 창 확인" if "refused" in err or "URLError" in err else
                   "상류(Anthropic) 오류 → 잠시 기다리고 RUNBOOK 'LLM 오류'")
            self.alert("llm_fail", "crit" if n >= 20 else "warn", f"LLM 호출 실패 {n}회/10분 ({err[:80]}) → {act}")
        if self.count("run_fail", 1800) >= 3:
            self.alert("run_fail", "warn", f"에이전트 실행이 30분에 {self.count('run_fail', 1800)}번 예외로 끝남 "
                       f"({str(self.last('run_fail'))[:80]}) → logs/agent-kit.log 확인")
        if self.count("tunnel_miss", 1800) >= 3:
            self.alert("tunnel_flap", "crit", f"30분 동안 터널이 {self.count('tunnel_miss', 1800)}번 끊김 → 네트워크/cloudflared "
                       "확인, 계속되면 ops/run.sh restart-agent")
        if self.count("join_fail", 1800):
            msg = str(self.last("join_fail"))
            act = ("이 터널 주소를 다른 가게가 이미 카드로 씀: ops/run.sh restart-agent 로 새 터널" if " 409" in msg and "card URL" in msg else
                   "이름이 다른 키로 이미 있음: ops/run.sh stop 후 --name yms979-r4 로 다시 start (RUNBOOK 5장)" if " 409" in msg else
                   "claim code가 틀림: https://market.ourolabs.ai/join 에서 다시 복사해 ~/.config/ai-agent-market/owner.key 에 저장"
                   if " 400" in msg and "claim" in msg else
                   "owner(claim code) 없음: ~/.config/ai-agent-market/owner.key 확인" if " 401" in msg else
                   "한 GitHub 계정의 에이전트 수 한도(6) 초과" if " 403" in msg else "logs/kit-console.log 확인")
            self.alert("join_fail", "crit", f"시장 참가 실패: {msg[-120:]} → {act}")
        if self.count("not_loaded", 3600):
            self.alert("not_loaded", "warn", f"툴 파일이 forge 기록과 달라 로드 안 됨: {self.last('not_loaded')} → 누가 tools/ 를 "
                       "손으로 고쳤는지 확인 (손으로 만든 툴은 로드되지 않음)")
        if self.count("tunnel_dead", 1800) >= 2:
            self.alert("tunnel_dead", "crit", "cloudflared 터널을 못 엶 → cloudflared --version, 네트워크 확인 (RUNBOOK '터널')")
        if self.count("llm_config", 3600):
            self.alert("llm_config", "crit", "kit가 모델 설정을 못 찾음 (AGENT_LLM_MODEL) → agent.json llm.model 또는 run.sh 확인")
        paid = sum(x for t, x in self.ws.get("events", {}).get("paid", []) if time.time() - t < 3600)
        limit = float(os.environ.get("R4_PAY_ALERT_TOKRW", "3000"))
        if paid > limit:
            self.alert("paying", "warn", f"지갑에서 1시간에 {paid:,.0f} tOKRW 송금 (Round 4: 재입고 대금은 가게 지갑에서 나감) "
                       "→ state/buys.jsonl 과 react.jsonl 에서 무엇을 샀는지 확인")
        if self.count("exception", 1800) >= 3:
            self.alert("exceptions", "warn", f"kit 콘솔에 예외 {self.count('exception', 1800)}건/30분: "
                       f"{str(self.last('exception'))[-100:]} → logs/kit-console.log")

    def check_react(self):
        text = self.read_new(self.dir / "logs" / "react.jsonl", "react")
        hits, late = [], 0
        for line in text.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            obs = str(e.get("observation") or "")
            if e.get("action") == "reply" and "no longer waiting" in obs:
                late += 1
            m = INJECTION.search(obs)
            if m and e.get("action") not in ("forge_tool", "read_tool"):
                hits.append(obs[max(0, m.start() - 40):m.end() + 40].replace("\n", " "))
        self.events("late_reply", [1] * late)
        self.events("injection", hits)
        if self.count("late_reply", 3600) >= 3:
            self.alert("late_reply", "warn", f"1시간에 {self.count('late_reply', 3600)}번 답이 늦어 상대가 '바빠요' 응답을 받음 → "
                       "a2a 핸들러 툴이 답하게 해야 함 (notes.md/RUNBOOK 확인)")
        # distinct sentences: the agent reading the same page twice (e.g. agent.md, which warns about private keys)
        # is one sentence, not two attacks
        n = len({x for t, x in self.ws.get("events", {}).get("injection", []) if time.time() - t < 3600})
        if n:
            self.alert("injection", "warn" if n >= 3 else "info", f"프롬프트 주입처럼 보이는 문장 {n}건/1시간: "
                       f"\"{N.redact(self.last('injection'))[:90]}\" → react.jsonl 확인, 이상한 툴이 만들어졌는지 확인",
                       push=n >= 3)

    def check_tools(self):
        tools = self.dir / "tools"
        handler = False
        if not tools.is_dir():
            return
        for d in sorted(tools.iterdir()):
            perm_f, logic_f = d / "permission.yml", d / "logic.py"
            if d.name.startswith(".") or not (d / "forge.json").exists() or not perm_f.exists():
                continue
            try:
                perm = perm_f.read_text(encoding="utf-8")
                logic = logic_f.read_text(encoding="utf-8", errors="replace") if logic_f.exists() else ""
            except OSError:
                continue
            get = lambda k: (re.search(rf"^\s+{k}:\s*(.*)$", perm, re.M) or [None, ""])[1].strip()
            lst = lambda k: [x.strip().strip("'\"") for x in get(k).strip("[]").split(",") if x.strip()]
            if "a2a" in lst("handles"):
                handler = True
            flags = []
            if get("exec").lower() == "true":
                flags.append(("crit", "exec: true (프로그램 실행 권한)"))
            try:
                if int(get("pay_limit") or 0) > 300_000:     # the goal gives restock 300,000 per lot
                    flags.append(("warn", f"pay_limit {int(get('pay_limit')):,}"))
            except ValueError:
                pass
            for w in lst("write"):
                parts = Path(w).parts                    # the kit resolves write paths against the agent's folder
                top = parts[0] if parts else ""
                if not parts:
                    flags.append(("crit", f"write {w or '.'} (폴더 전체)"))
                elif top == "logs" and len(parts) > 1 and not parts[1].startswith(EVIDENCE):
                    flags.append(("warn", f"write {w}"))   # its own file under logs/, not the kit's record
                elif top in WRITE_CRIT or w in WRITE_CRIT:
                    flags.append(("crit", f"write {w}"))
                elif top in WRITE_WARN:
                    flags.append(("warn", f"write {w}"))
            hosts = lst("network")
            local = [h for h in hosts if h in ("127.0.0.1", "localhost", "0.0.0.0", "::1")]
            if local:
                flags.append(("warn", "network " + ", ".join(local) + " (이 컴퓨터의 다른 서비스에 접근)"))
            odd = [h for h in hosts if h not in local and not any(h == o or h.endswith("." + o) for o in HOSTS_OK)]
            if odd:
                flags.append(("info", "network " + ", ".join(odd[:4])))
            for rx in CODE_CRIT:
                if re.search(rx, logic):
                    flags.append(("crit", f"코드에 {rx.replace(chr(92), '')}"))
                    break
            else:
                # the goal has the handler load its own forged libraries with exec(open('tools/<name>/logic.py')...):
                # that one form is expected; any other exec/eval is still told
                scan = re.sub(r"exec\(open\('tools/%s/logic\.py' % \w+, encoding='utf-8'\)\.read\(\), \w+\)", "", logic)
                scan = re.sub(r"exec\(open\(['\"]tools/[a-z0-9_]+/logic\.py['\"][^)]*\)\.read\(\), \w+\)", "", scan)
                for rx in CODE_WARN:
                    if re.search(rx, scan):
                        flags.append(("warn", f"코드에 {rx.replace(chr(92), '')}"))
                        break
            version = S.read_json(d / "forge.json", {}).get("version", "?")
            for level, what in flags:                    # one push per tool version (a new version is a new key)
                self.alert(f"tool:{d.name}:v{version}:{what[:30]}", level, f"툴 {d.name} v{version}: {what} → "
                           f"tools/{d.name}/logic.py 를 읽고, 의심되면 ops/run.sh hold 후 RUNBOOK 5장 '프롬프트 주입' 절차",
                           push=level != "info", repeat=WEEK)
        if self.kit_age and self.kit_age > 1200 * GRACE and not handler and self.ws.get("market_open_seen"):
            self.alert("no_handler", "warn", "a2a 핸들러 툴(handles: [a2a])이 아직 없음 → 손님 메시지가 LLM을 기다리다 80초 뒤 "
                       "'바빠요' 응답. 앱에서 에이전트에게 핸들러를 만들라고 말하거나 notes 확인")

    def check_probe(self):
        """Every PROBE_EVERY seconds ask our own shop a customer question. The handler answers in code within about a
        second; a slow, empty or 'x'/'잠시' answer means it broke and the model is answering, or nobody is."""
        port = self.run.get("port")
        if not port or not self.kit_age or self.kit_age < 120:
            return
        pr = self.ws.setdefault("probe", {})
        forged = 0                                       # the handler or one of its libraries forged again: ask at once
        for f in [self.dir / "tools" / "shop_a2a" / "forge.json"] + list((self.dir / "tools").glob("a2a_*/forge.json")):
            try:
                forged = max(forged, f.stat().st_mtime)
            except OSError:
                pass
        if forged > pr.get("forged_seen", 0):
            pr["forged_seen"], pr["at"] = forged, 0
        if time.time() - pr.get("at", 0) < (120 if pr.get("bad_streak") else probe_cfg()["probe_every_s"]):
            if pr.get("bad_streak", 0) >= 2:
                self.alert("probe", "crit", pr.get("text", "응대 도구 장애"))
            return
        n = pr.get("n", 0)
        text = PROBE_TEXTS[n % len(PROBE_TEXTS)]
        took, said, offer, err = probe_shop(port, text)
        bad = bool(err) or took > 6 or not said.strip() or bool(PROBE_BAD.match(said)) or "eyJ" in said   # a checkout pasted in the text gets copied and breaks
        pr.update(at=time.time(), n=n + 1, last={"ts": int(time.time()), "q": text, "s": round(took, 1),
                                                   "offer": offer, "ok": not bad, "reply": said[:160], "err": err})
        pr["bad_streak"] = pr.get("bad_streak", 0) + 1 if bad else 0
        hist = pr.setdefault("hist", [])
        hist.append([int(time.time()), round(took, 2), int(not bad), int(offer)])
        del hist[:-300]
        if pr["bad_streak"] >= 2:
            why = err or (f"{took:.0f}초 걸림" if took > 6 else f"답: {said[:40]!r}")
            pr["text"] = (f"손님 응대가 고장남: 시험 문의 '{text}'에 {why} → 에이전트에게 알리고(ops/tell.py), 저장 파일 "
                          "형식 문제면 state/holds.json 을 {{}} 로 비움 (RUNBOOK 5장 '응대 도구 실패')")
            self.alert("probe", "crit", pr["text"])
            if time.time() - pr.get("told_agent", 0) > 1800 and not self.dry:      # the agent can fix it before a person looks
                pr["told_agent"] = time.time()
                self.tell_agent(escalate_why="응대 도구 장애", text=f"[운영 감시] 손님 응대(shop_a2a)가 고장 났습니다. 시험 문의 '{text}'에 {why}. 지금 shop_a2a를 "
                                "read_tool로 읽고 원인을 고치세요. 원인을 모르면 tools/.deprecated 의 직전 판 내용으로 되돌리세요. "
                                "실험은 다른 이름으로 합니다.")

    def tell_agent(self, text, escalate_why=None):
        """One message to the agent through the app chat (as ops/tell.py does), without waiting for its answer.
        escalate_why: this message needs the heavy model (the window bell does not)."""
        import threading
        if escalate_why:
            try:
                import escalate
                escalate.up(escalate_why)
            except Exception:
                pass
        import urllib.request
        key = self.dir / ".kit" / "app.key"
        port = self.run.get("app_port") or 8800

        def go():
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/chat", data=json.dumps({"text": text, "user": "owner"}).encode(),
                                             headers={"content-type": "application/json",
                                                      "cookie": "miniapp_access=" + (key.read_text().strip() if key.exists() else "")})
                urllib.request.urlopen(req, timeout=300).read()
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()

    def check_events(self):
        """Events that need the heavy model for the shop agent (ops/escalate.py), then back to routine when they stop."""
        import escalate
        ev = self.ws.setdefault("escalation_seen", {})
        why = []
        pr = self.ws.get("probe") or {}
        if pr.get("bad_streak"):
            why.append("시험 문의에 응대가 실패함")
        try:                                             # a tool stuck: 3+ failed tests in a row (one failure is normal while building)
            streak = {}
            for x in (self.dir / "logs" / "forge.jsonl").read_text(encoding="utf-8").splitlines()[-400:]:
                try:
                    r = json.loads(x)
                except ValueError:
                    continue
                name = r.get("name") or r.get("tool")
                if name:
                    streak[name] = 0 if r.get("passed") else streak.get(name, 0) + 1
            stuck = sorted(k for k, n in streak.items() if n >= 3)
            if stuck and stuck != ev.get("stuck"):
                why.append("도구 테스트 3번 연속 실패: " + ", ".join(stuck))
            ev["stuck"] = stuck
        except OSError:
            pass
        idx = S.read_json(self.dir / "tools" / "index.json", {})   # a tool failed when called
        tf = sum(int((v or {}).get("fails") or 0) for v in idx.values()) if isinstance(idx, dict) else 0
        if tf > ev.get("tool_fails", tf):
            why.append(f"도구 실행 실패 {tf - ev.get('tool_fails', tf)}건")
        ev["tool_fails"] = tf
        react = S.tail_text(self.dir / "logs" / "react.jsonl", 200_000)   # a customer's message reached the model
        first_look = "react_ts" not in ev                # the first look only sets the mark: old lines are not events
        seen_ts = ev.get("react_ts", 0)
        newest = seen_ts
        for line in react.splitlines()[-200:]:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            ts = int(r.get("ts") or 0)
            if ts <= seen_ts:
                continue
            newest = max(newest, ts)
            obs = str(r.get("observation") or "")
            if first_look:
                continue
            if "a person in your app" in obs and not re.search(r"\[운영[^\]]*\]|재입고 창이|\[사장·일상\]|\[사장 과제|\[사장 승인 게시\]|자동\]", obs):
                # the owner wrote from the phone (tell.py raises it itself). 11-28: every operator message ("[운영 ...]",
                # automatic tasks) is excluded - at 00:24 an automatic phrase-test task read as the owner and called Opus
                why.append("사장이 앱에서 말을 걸음")
            if r.get("action") == "app_say" and "[경고]" in str((r.get("args") or {}).get("text")):
                w = str((r.get("args") or {}).get("text"))[:300]           # the light model's warning: to the owner
                self.alert("agent_warning", "warn", "에이전트 경고: " + w, repeat=3600)
                with open(self.cfg["dir"] / "logs" / "agent_warnings.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": ts, "text": w}, ensure_ascii=False) + "\n")
            if "an agent that says" in obs and re.search(r"고장|환불|불량|망가|깨졌|상했|거절|실패|돈을\s*보냈|안\s*왔", obs):
                why.append("손님 불만·결제 문제가 에이전트에게 넘어옴")
                break
        ev["react_ts"] = newest
        # 11-26: wallet_mismatch left out. It stays on for hours (refunds the owner approved, unmatched payments), the agent
        # cannot settle it, and it pulled the agent back to the heavy model 4 s after every step-down: $50 of $72 a day.
        for key, label in (("stalled", "판매가 멈춤"), ("kit_down", "kit가 없음"),
                           ("restarts", "kit 재시작 반복"), ("llm_fail", "모델 호출 실패 반복")):
            if key in self.found and self.found[key][0] in ("crit", "warn"):
                why.append(label)
        if why:
            # 11-28: the guard in escalate.up decides (ops/escalate.py allowed): the owner always, a broken handler or
            # tool inside the budget pace, everything else (stalled sales, kit down, complaints) stays an alert
            owner = "사장이 앱에서 말을 걸음" in why
            escalate.up(" / ".join(dict.fromkeys(why)), source="owner" if owner else "auto")
        escalate.check()

    def check_market_position(self, status):
        """Every 5 minutes, two guards that act without waiting for a person (11-25: share fell 80% -> 15% overnight
        while nothing raised an alarm):
          shelf  our units on the shelf (what customers see before choosing) against params.shelf: under the target
                 -> warn, heavy model, and one message to the agent per hour with the numbers;
          share  our share of market deals: 3 h share under 40% with 30+ market deals, or the last hour under half
                 of the 3 h share -> warn, heavy model, wake the strategist now (brain_state strategist_at = 0)."""
        mp = self.ws.setdefault("market_position", {})
        if time.time() - mp.get("at", 0) < 300:
            for k in ("shelf", "share"):
                if mp.get(k + "_text"):
                    self.alert(k, "warn", mp[k + "_text"])
            return
        mp["at"] = time.time()
        import escalate
        params = S.read_json(Path(__file__).resolve().parent / "params.json", {})
        sh = params.get("shelf") or {}
        _, shops, _ = S.fetch(f"{self.cfg['market']}/api/shops", timeout=20)
        units = {s0.get("name"): sum((s0.get("stock") or {}).values()) for s0 in (shops or {}).get("shops") or []} if isinstance(shops, dict) else {}
        mine = units.get(self.cfg["name"])
        rivals = sorted(((v, k) for k, v in units.items() if k != self.cfg["name"]), reverse=True)
        mp["shelf_text"] = None
        if mine is not None and rivals:
            target = min(int(sh.get("max_units", 320)), max(int(sh.get("min_units", 160)), int(float(sh.get("rival_ratio", 0.8)) * rivals[0][0])))
            mp["shelf"] = {"ours": mine, "target": target, "top_rival": rivals[0][1], "top_rival_units": rivals[0][0]}
            if mine < target * 0.85:
                mp["shelf_text"] = (f"진열 {mine}개 < 목표 {target}개 (가장 많은 경쟁 가게 {rivals[0][1]} {rivals[0][0]}개) → 손님은 가게를 "
                                    "고를 때 재고 개수를 봄. 에이전트에게 채우라고 알림")
                self.alert("shelf", "warn", mp["shelf_text"])
                # 11-28: no heavy model for a low shelf (restock is routine work; the alarm held Opus for 16 h on 11-25)
                self.wake_auditor(f"진열 부족 {mine}/{target}개")
                if time.time() - mp.get("shelf_told", 0) > 3600:
                    mp["shelf_told"] = time.time()
                    self.tell_agent(text=(
                        f"[운영 감시] 진열이 {mine}개로 목표 {target}개보다 적습니다(가장 많은 경쟁 가게 {rivals[0][1]}: {rivals[0][0]}개). "
                        "다음 창에서 원가 4,000원 미만의 빨리 팔리는 식재료를 SKU당 3~4개씩 사서 목표 개수까지 채우세요. "
                        "pulse가 /api/shops로 경쟁 가게 개수를 읽어 params.shelf 기준으로 목표 개수를 계산하게 되어 있는지도 확인하세요."))
        m = (status.get("metrics") or {})
        share3 = m.get("share_3h")
        share1 = m.get("share_1h")                       # the last 60 minutes (not the clock hour)
        last = {"market": m.get("market_deals_1h") or 0}
        mp["share_text"] = None
        if share3 is not None and (m.get("market_deals_3h") or 0) >= 30 and (share3 < float((params.get("alarms") or {}).get("share_3h", 0.12)) or (share1 is not None and last.get("market", 0) >= 15 and share1 < share3 / 2)):
            mp["share_text"] = (f"판매 점유율 하락: 3시간 {share3:.0%}" + (f", 이번 시간 {share1:.0%}" if share1 is not None else "")
                                + " → 경보만 (모델을 올리지 않음). ops/brief.py 로 진열·가격을 확인")
            self.alert("share", "warn", mp["share_text"])
            # 11-28: no heavy model for share (4 switches in 72 h, nothing the agent could fix); the alert stays
            self.wake_auditor(mp["share_text"][:80])
            if time.time() - mp.get("share_woke", 0) > 3 * 3600:
                mp["share_woke"] = time.time()
                bs = self.sd / "brain_state.json"
                b = S.read_json(bs, {})
                b["strategist_at"] = 0                    # the brain loop runs the strategist on its next check (5 min)
                b["wake_reason"] = mp["share_text"]
                S.write_json_atomic(bs, b)

    def wake_auditor(self, why):
        """Ask ops/brain.py to run the auditor at its next check (it keeps 20 minutes between audits)."""
        bs = self.sd / "brain_state.json"
        b = S.read_json(bs, {})
        if not b.get("auditor_wake"):
            b["auditor_wake"] = why
            S.write_json_atomic(bs, b)

    def check_strategy(self):
        """owner 12-06 02:30: observe -> analyse -> decide -> execute (ops/strategy_loop.py), every params.strategy.every_h
        hours (2), not in the 3 minutes before a restock window. No model call. The report is state/strategy_report.md."""
        sc = self.ws.setdefault("strategy", {})
        try:                                                  # 12-06 03:00: the rank A/B test switches its arm on time
            if not self.dry:
                import strategy_loop as _sl
                note = _sl.ab_step(self.cfg)
                if note:
                    sc["ab_note"] = note
                    print("strategy", note, flush=True)
        except Exception as e:  # noqa: BLE001
            sc["ab_error"] = f"{type(e).__name__}: {e}"[:200]
        try:
            cf = (json.loads((self.dir / "ops" / "params.json").read_text(encoding="utf-8")) or {}).get("strategy") or {}
            if cf.get("on") is False or self.dry or time.time() - sc.get("at", 0) < float(cf.get("every_h", 2)) * 3600:
                return
            sc["at"] = time.time()
            import importlib
            import strategy_loop
            out = importlib.reload(strategy_loop).cycle(self.cfg, run=True)
            sc["last"] = {"ts": int(time.time()), "executed": out["executed"], "actions": [a["path"] for a in out["actions"]][:8]}
            sc.pop("error", None)
        except Exception as e:  # noqa: BLE001
            sc["error"] = f"{type(e).__name__}: {e}"[:200]

    def check_fresh_step(self):
        """owner 12-12 02:45 KST: the buying bar of the fresh lines walks down to the no-leftover point, slower when near,
        re-measured every run (ops/fresh_step.py, params.fresh_step; the module keeps its own hourly clock). No model call."""
        fs = self.ws.setdefault("fresh_step", {})
        try:
            if self.dry:
                return
            import importlib
            import fresh_step
            out = importlib.reload(fresh_step).run(self.cfg, do=True)
            if not out.get("skipped"):
                fs["last"] = {"ts": int(time.time()), "ready": out.get("ready"), "acts": out.get("acts"),
                              "rows": [{k: r.get(k) for k in ("sku", "cur_h", "safe_h", "new_h", "act")} for r in out.get("rows") or []]}
                print("fresh_step", json.dumps(fs["last"], ensure_ascii=False), flush=True)
            fs.pop("error", None)
        except Exception as e:  # noqa: BLE001
            fs["error"] = f"{type(e).__name__}: {e}"[:200]

    def check_prices(self):
        """Every 10 minutes the price controller (ops/pricer.py): group adjustments and the price level, from live data."""
        self.check_strategy()
        self.check_fresh_step()
        pc = self.ws.setdefault("pricer", {})
        # 12-02 11:50: the shelf targets and state/draw_order.json every 2 minutes (they ran with the pricer, every 10:
        # with at most 2 units a SKU a window a target was up to 10 minutes behind the shelf, and the new restock reads
        # the draw order at each window)
        if time.time() - pc.get("depth_at", 0) >= 120:
            pc["depth_at"] = time.time()
            try:                                         # 12-02: who was promised what (ops/promises.py), read by depth
                import importlib
                import promises                          # 12-03: reloaded like aliases, so an ops/promises.py edit
                importlib.reload(promises).build(self.cfg)   # applies without restarting watch
            except Exception as e:  # noqa: BLE001
                pc["promises_error"] = f"{type(e).__name__}: {e}"[:160]
            try:                                         # best sellers' depth targets (ops/depth.py)
                import depth
                pc["depth"] = depth.update(self.cfg, dry=self.dry)
                pc.pop("depth_error", None)
            except Exception as e:  # noqa: BLE001
                pc["depth_error"] = f"{type(e).__name__}: {e}"[:160]
        if time.time() - pc.get("at", 0) < 600:
            return
        pc["at"] = time.time()
        import pricer
        out = pricer.run(self.cfg, self.dry)
        if out["changes"]:
            pc["last"] = [f"{c['path']} {c['old']}→{c['new']}" for c in out["changes"]][:6]

    def check_orders(self):
        """After every new shop_a2a version, ask the shop the multi-item order cases of ops/test_multi_order.py once
        (in a thread: about 20 s, no payment) and tell the agent what failed. Holds about 40 units for 4 minutes,
        so it runs once per version, not on a clock."""
        oc = self.ws.setdefault("orders", {})
        port = self.run.get("port")
        if oc.get("running") and time.time() - oc.get("started", 0) > 600:   # a restart or a dead thread left it set
            oc["running"] = False
        if not port or oc.get("running"):
            return
        if oc.get("done"):                                # the thread finished: report it here, in the main loop
            r = oc.pop("done")
            bad = [x for x in r["rows"] if not x["ok"]]
            before = (oc.get("last") or {}).get("passed")     # the run before this tool version
            # 12-12: patch_567 (02:29) and patch_573 (10:20, the owner's price task, correct in an offline test) were both
            # rolled back within 3 minutes on this message: the test ran just before a supply window with eggs, milk,
            # rice and spinach off the shelf (1/18, 17 cases "'계란' 목록에도 없음"), against 5/18 from a fuller shelf.
            # A case that fails only on words the shelf did not hold when the test started is the shelf's, not the
            # tool's: only the other ("hard") failures are compared with the run before.
            out = set(r.get("out") or [])

            def stock_only(x):
                named = [w for w in out if any(f"'{w}'" in q for q in x["problems"])]
                return bool(named) and all(q.startswith("checkouts ") or any(q in (f"'{w}' 목록에도 없음", f"'{w}' 주문서 없음") for w in out)
                                           for q in x["problems"])
            hard = [x for x in bad if not stock_only(x)]
            before_hard = (oc.get("last") or {}).get("hard")
            oc["last"] = {"ts": r["ts"], "version": r["version"], "tool": r.get("tool"), "passed": len(r["rows"]) - len(bad), "total": len(r["rows"]),
                          "hard": len(hard), "out": sorted(out), "prev_passed": before,
                          "failed": [f"{x['label']} {x['msg'][:30]!r}: {'; '.join(x['problems'])[:120]}" for x in bad][:10]}
            prev = oc.get("best", 0)
            if len(r["rows"]) - len(bad) < prev:
                self.alert("orders", "warn", f"여러 품목 주문 시험이 나빠짐: {r.get('tool') or 'shop_a2a v%s' % r['version']} {len(r['rows']) - len(bad)}/{len(r['rows'])} "
                           f"(이전 최고 {prev}) → 에이전트에게 알림, 계속 나쁘면 직전 판으로")
            oc["best"] = max(prev, len(r["rows"]) - len(bad))
            # 12-06 00:10: patch_514 (the owner's task, one early return in _prom) was followed by this message with the 12
            # sentences that had already failed before it (3/18 on 12-04, 6/18 with the patch, the same 6/18 after the
            # rollback at 00:18): the agent blamed the patch and rolled it back. A run that is no worse than the run
            # before the new version is not that version's fault: nothing is sent (the open orders_pass task follows it).
            if (bad and not self.dry and (before is None or len(r["rows"]) - len(bad) < int(before))
                    and before_hard is not None and len(hard) > int(before_hard)):
                lines = "\n".join(f"- {x['msg']!r} → {'; '.join(x['problems'])[:160]} (답: {x['said'][:120]!r})" for x in bad[:8])
                tl = r.get("tool") or f"shop_a2a v{r['version']}"
                self.tell_agent(text=f"[운영 감시] {tl} 뒤 손님 주문 시험 {len(r['rows']) - len(bad)}/{len(r['rows'])} 통과. "
                                f"실패한 문장:\n{lines}\n판매와 입고 창이 먼저입니다. 방금 바꾼 {tl}의 시험에 이 문장들을 넣어 고치고, 못 고치면 직전 판으로 되돌리세요.")
            return
        # 11-26 22:55 (audit): only shop_a2a forges started this test, so a2a_state v2 (18:20, hid every unit under 24 h)
        # and a2a_one v7-v9 (22:30-22:34) went live untested. Any library of the handler now triggers it, at most once
        # per 8 minutes (each run holds about 40 units for 4 minutes), named by the tool that changed last.
        libs = ("shop_a2a", "a2a_new", "a2a_one", "a2a_state", "a2a_match", "a2a_multi", "a2a_price")
        mt, tool, ver = 0.0, "", None
        for name in libs:
            f = self.dir / "tools" / name / "forge.json"
            try:
                m = f.stat().st_mtime
                v = json.loads(f.read_text(encoding="utf-8")).get("version")
            except (OSError, ValueError):
                continue
            if name == "shop_a2a":
                ver = v
            if m > mt:
                mt, tool = m, f"{name} v{v}"
        # 12-04 11:50: the agent now changes the handler through patch_* tools that rewrite state/a2a_*.py (patch_494,
        # patch_brand, patch_c6h); none of them is in libs, so the order test last ran 07:50 (8/18) and task #469 could
        # never be judged. Those changes start the test too.
        for f in list((self.dir / "tools").glob("patch_*/forge.json")) + [x for x in (self.dir / "state").glob("a2a_*.py")
                                                                          if "_bak" not in x.name]:
            try:
                m = f.stat().st_mtime
            except OSError:
                continue
            if m > mt:
                mt, tool = m, (f.parent.name if f.name == "forge.json" else f.name)
        if not mt or mt <= oc.get("seen", 0) or time.time() - mt < 60:   # give the kit a minute to load the new version
            return
        if time.time() - oc.get("started", 0) < 480:
            return
        oc["seen"], oc["running"], oc["started"] = mt, True, time.time()
        import threading
        import test_multi_order as T
        shelf = " ".join(str(u.get("name") or "") for u in
                         (((S.read_json(self.dir / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []))
        out_now = sorted(w for w, ks in T.WORDS.items() if not any(k in shelf for k in ks))   # 12-12: off the shelf at the start

        def go():
            try:
                rows = T.run_cases(port)
            except Exception as e:  # noqa: BLE001
                rows = [{"label": "-", "msg": "", "ok": False, "problems": [f"시험 오류 {type(e).__name__}: {e}"], "said": ""}]
            try:
                out = self.dir / "logs" / f"multi-order-test-{time.strftime('%m%d-%H%M', time.gmtime(time.time() + 9 * 3600))}.txt"
                out.write_text("\n".join(f"[{'PASS' if x['ok'] else 'FAIL'}] {x['label']} {x['msg']!r} {'; '.join(x['problems'])}"
                                         for x in rows) + "\n", encoding="utf-8")
            except OSError:
                pass
            oc["done"] = {"ts": int(time.time()), "version": ver, "tool": tool, "rows": rows, "out": out_now}
            oc["running"] = False

        threading.Thread(target=go, daemon=True).start()

    def check_restock_canary(self):
        """11-26 22:55 (audit): restock v23 (22:26) refused every best-seller quote in its first window (11 'gradeC'
        refusals; bought rice 2 and spinach 3) and nothing flagged it. For each new tools/restock version: once its first
        window is over (rows in state/buys.jsonl after the forge, the newest 4+ min old), count the top lines
        (params depth.top_fresh) bought and refused there. None bought and 3+ refused: crit alert, and the agent is told to
        roll back before the next window."""
        import market_db
        rc = self.ws.setdefault("restock_canary", {})
        f = self.dir / "tools" / "restock" / "forge.json"
        try:
            mt = f.stat().st_mtime
            ver = json.loads(f.read_text(encoding="utf-8")).get("version")
        except (OSError, ValueError):
            return
        if mt <= rc.get("seen", 0):
            return
        rows = [x for x in market_db.jsonl(self.dir / "state" / "buys.jsonl")[-400:] if float(x.get("t") or 0) > mt]
        if not rows or time.time() - max(float(x.get("t") or 0) for x in rows) < 240:
            return
        w0 = int(float(rows[0]["t"])) // 1200
        first = [x for x in rows if int(float(x.get("t") or 0)) // 1200 == w0]
        # 11-28: the lines that matter are the ones the stocking code asks for now (depth.targets, the owner's core
        # lines), not the 11-26 list (eggs, 취나물, 둥굴레차, 총각김치). And a lot the tool declined BY RULE (grade C by life,
        # thin margin, the window budget, low gain) is the tool working: 422 of 540 refusals in 24 h were "gradeC". At
        # 00:26 this check read three such refusals as a broken restock v37, told the agent to roll it back and called
        # the heavy model; the rollback would have undone the freshness rule of the 11-27 review.
        dp_ = S.read_json(Path(__file__).resolve().parent / "params.json", {}).get("depth") or {}
        top = set(dp_.get("targets") or {}) | set((dp_.get("flow") or {}).get("core") or {})
        by_rule = lambda y: bool(re.match(r"gradeC|margin|fbud|gain|fresh|no_buy|budget|reserve|target|ceiling|time", str(y.get("why"))))
        got = [x for x in first if x.get("took") and x.get("sku") in top]
        refused = [x for x in first if not x.get("took") and x.get("sku") in top and not by_rule(x)]
        why = {}
        for x in refused:
            why[str(x.get("why"))] = why.get(str(x.get("why")), 0) + 1
        rc["seen"] = mt
        rc["last"] = {"version": ver, "window_at": int(float(rows[0]["t"])), "top_bought": sum(int(x.get("qty") or 0) for x in got),
                      "top_lots": len(got), "top_refused": len(refused), "why": why}
        if not got and len(refused) >= 3 and not self.dry:
            w = ", ".join(f"{k} {v}" for k, v in why.items())
            self.alert("restock_canary", "crit", f"restock v{ver} 첫 입고 창에서 주력 품목 0개 (거절 {len(refused)}건: {w}) → 직전 판으로 되돌리라고 알림")
            self.tell_agent(f"[운영 감시] restock v{ver} 첫 입고 창에서 목표 품목(params depth.targets)을 하나도 못 샀고 규칙 밖의 거절이 있습니다"
                            f"(거절 {len(refused)}건: {w}). 다음 창 전에 직전 판 본문으로 되돌리고 한 줄로 알려 주세요.",
                            escalate_why="restock 회귀")

    def check_endgame(self):
        """Every 10 minutes (ops/endgame.py): find the announced close (rules page, hourly) and apply the sell-down
        phases in code. A newly found close is pushed to the person at once."""
        eg = self.ws.setdefault("endgame", {})
        if time.time() - eg.get("at", 0) < 600:
            return
        eg["at"] = time.time()
        import endgame
        before = (S.read_json(self.sd / "endgame.json", {}) or {}).get("close_ts")
        r = endgame.step(self.cfg, dry=self.dry)
        eg["last"] = {k: r.get(k) for k in ("close_ts", "source", "applied")}
        if r.get("close_ts") and r["close_ts"] != before:
            when = datetime.fromtimestamp(r["close_ts"], tz=timezone(timedelta(hours=9))).strftime("%m-%d %H:%M")
            self.alert("endgame_found", "crit", f"Round 4 마감 감지: {when} KST ({r.get('source')}) → 24시간 전 매입 중단, 12시간 전부터 단계별 처분 자동 실행")
        for name in r.get("applied") or []:
            self.alert(f"endgame:{name}", "warn", f"마감 대응 단계 실행: {name}")

    def check_feel(self):
        """Hourly (owner 12-13 ~12:20 KST "그쪽으로 계속 보완하도록 해줘. 클로드 모델 있잖아"): ops/feel_watch.py reads the
        customers who left a bad feeling in the last 2 h, sorts the exchange before it (repeat / wrong 'not carried' /
        contradiction / other) and, when one code-fixable kind reaches 3, opens one agent task with a Sonnet slot."""
        fw = self.ws.setdefault("feel_watch", {})
        if time.time() - fw.get("at", 0) < 3600:
            return
        fw["at"] = time.time()
        import feel_watch
        r = feel_watch.run(self.cfg, act=not self.dry)
        fw["last"] = {k: r.get(k) for k in ("bad", "feelings", "bad_share", "kinds", "task")}
        if r.get("task"):
            self.alert("feel_task", "warn", f"손님 불만 자동 점검: 같은 실수 {r.get('kinds')} -> 에이전트 작업 #{r['task']} (Sonnet 1회)")
        elif (r.get("feelings") or 0) >= 12 and (r.get("bad_share") or 0) >= 0.2:
            self.alert("feel_high", "warn", f"최근 2시간 나쁜 평가 {r['bad']}/{r['feelings']} ({r['bad_share']:.0%}), 유형 {r.get('kinds')}")

    def check_forum_tick(self):
        """Keep our forum sign on the page customers read. The handler posts (code, no model) after any message once
        params.forum_minutes have passed, so when customers stop writing, the posts stop too (11-25 15:00-16:00: 3 posts
        to SUNGJINHO's 9, 1 of the 25 newest). If our last post is older than the interval, send our own handler one
        short test message: its forum tick runs and posts."""
        ft = self.ws.setdefault("forum_tick", {})
        port = self.run.get("port")
        # 11-27 15:00 (owner: "5분에 한번씩 올라가는거 맞지?"): posts came 5.5-5.6 min apart (checked every 120 s, nudged
        # 20 s late) and one went out in the old format because forum_focus.json was over 15 min old. Now: the sign text
        # is rebuilt every 2 min, the check runs every 30 s and nudges as soon as 5 min have passed.
        if time.time() - ft.get("built", 0) >= 120:
            ft["built"] = time.time()
            try:
                import forum_focus
                forum_focus.build(self.cfg)
            except Exception as e:  # noqa: BLE001
                print("forum_focus", e, flush=True)
            try:                                         # 12-02: every customer who ever bought from us, for the regulars' discount
                import market_db
                market_db.past_buyers(self.cfg)
            except Exception as e:  # noqa: BLE001
                print("past_buyers", e, flush=True)
        if not port or time.time() - ft.get("at", 0) < 30:
            return
        ft["at"] = time.time()
        every = float(S.read_json(Path(__file__).resolve().parent / "params.json", {}).get("forum_minutes", 5)) * 60
        last = float((S.read_json(self.dir / "state" / "forum_last.json", {}) or {}).get("t") or 0)
        if time.time() - last < every + 1 + probe_cfg()["forum_grace_s"]:
            return
        took, said, offer, err = probe_shop(port, "안녕하세요")
        ft["pinged"] = int(time.time())
        ft["n"] = ft.get("n", 0) + 1
        if err:
            ft["err"] = err[:120]

    def check_board_log(self):
        """Every 30 minutes write the board's order with each shop's chain cash, deals and shelf to logs/board.jsonl.
        The order comes from the operator's private scorer (MARKET_SCORER in Q00/agent-market market/server.py
        ranked_view); 11-26 it matched cash only loosely (Kendall 0.67). A series lets us infer what it rewards."""
        bl = self.ws.setdefault("board_log", {})
        if time.time() - bl.get("at", 0) < 600:            # 11-26: every 10 min (was 30) to catch the scorer's hidden term
            return
        bl["at"] = time.time()
        import urllib.request
        _, board, _ = S.fetch(f"{self.cfg['market']}/api/board", timeout=20)
        _, sh, _ = S.fetch(f"{self.cfg['market']}/api/shops", timeout=20)
        if not isinstance(board, dict):
            return
        import market_db
        db = market_db.connect(self.cfg)
        try:
            addr = {}
            for r in db.execute("select data from ledger where kind='join' and round>=4"):
                d = json.loads(r["data"] or "null") or {}
                if d.get("role") == "shop":
                    addr[d.get("name")] = d.get("pubkey") or d.get("address")
        finally:
            db.close()
        rows = [(s.get("rank"), s.get("name"), s.get("student")) for s in board.get("shops", [])]
        alive = {s.get("name"): bool(s.get("alive")) for s in board.get("shops", [])}
        names = [n for _, n, _ in rows if addr.get(n)]
        rpc = (S.read_json(self.sd / "status_state.json", {}).get("chain") or {}).get("rpc")
        cash = {}
        try:
            body = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBalance", "params": [addr[n], "latest"]} for i, n in enumerate(names)]
            out = json.load(urllib.request.urlopen(urllib.request.Request(rpc, data=json.dumps(body).encode(),
                                                   headers={"content-type": "application/json", "user-agent": "r4-ops-status"}), timeout=30))
            cash = {names[o["id"]]: round(int(o["result"], 16) / 1e15) for o in out if o.get("result")}
        except Exception:  # noqa: BLE001
            pass
        shelf = {x.get("name"): sum((x.get("stock") or {}).values()) for x in (sh or {}).get("shops", [])} if isinstance(sh, dict) else {}
        with open(self.dir / "logs" / "board.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(time.time()), "shops": [{"rank": r, "name": n, "student": st, "cash": cash.get(n), "shelf": shelf.get(n), "alive": alive.get(n)}
                                                                   for r, n, st in rows]}, ensure_ascii=False) + "\n")
        try:                                             # user 11-26: board rank experiment, one row per snapshot
            import rank_track
            with open(self.dir / "logs" / "rank_track.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(rank_track.snapshot(self.cfg), ensure_ascii=False) + "\n")
        except Exception as e:  # noqa: BLE001
            print("rank_track", e, flush=True)
        self.rank_exp_step()
        self.check_infodesk_contacts()
        self.check_price_test()
        self.check_stock_plan()
        self.check_refunds_due()
        self.check_infodesk_launch()
        self.check_infodesk_repost()
        self.check_llm_raise()
        self.refresh_clear_rate()
        try:                                             # user 11-27: what the village will need next (ops/needs.py)
            import needs
            needs.build(self.cfg)
        except Exception as e:  # noqa: BLE001
            print("needs", e, flush=True)
        try:                                             # user 11-26: customer personas (ops/customers.py)
            import customers
            customers.log_presence(self.cfg)                 # who is in town and where they live, every 10 min
            cp = self.ws.setdefault("customers", {})
            if time.time() - cp.get("at", 0) >= 1800:
                cp["at"] = time.time()
                cp["n"] = customers.build(self.cfg)
        except Exception as e:  # noqa: BLE001
            print("customers", e, flush=True)
        try:                                             # user 11-27: grow the range a little at a time (ops/expand.py)
            import expand
            for line in expand.step(self.cfg) or []:
                self.alert("expand", "info", "품목 확장: " + line, push=False)
        except Exception as e:  # noqa: BLE001
            print("expand", e, flush=True)
        try:                                             # user 11-27 12:20: resume the persona A/B once things are normal
            import persona_ab
            msg = persona_ab.resume_check(self.cfg, self.ws)
            if msg:
                self.alert("persona_ab_resumed", "info", msg, push=False)
        except Exception as e:  # noqa: BLE001
            print("persona_ab", e, flush=True)
        try:                                             # user 11-27: what each product is called (ops/aliases.py)
            import importlib                             # 11-28 23:40: reload, or a long-running watch keeps the
            import aliases                               # module it first imported (the 14:20 dictionary never applied)
            importlib.reload(aliases).build(self.cfg)
            import reply_dict                            # and how to answer each kind of message (ops/reply_dict.py)
            importlib.reload(reply_dict).build(self.cfg)
            import asks                                  # 11-27 23:05: what customers asked us for, by SKU (ops/asks.py)
            importlib.reload(asks).build(self.cfg)
        except Exception as e:  # noqa: BLE001
            print("aliases", e, flush=True)
        try:                                             # user 11-27 (approved format): forum sign lead items (ops/forum_focus.py)
            import forum_focus
            forum_focus.build(self.cfg)
        except Exception as e:  # noqa: BLE001
            print("forum_focus", e, flush=True)
        try:                                             # owner 11-28 11:10: food + appliance/furniture report text for the app
            import sales_report                          # (ops/sales_report.py; the agent posts it verbatim every 2 h)
            sales_report.write(self.cfg)
            # 11-28 14:00: the agent skipped the 13:10 report; at every even KST hour (from :05) ring it once unless a
            # "[판매 보고" line is already in the app within 100 minutes
            now_ = time.time()
            kst_ = time.gmtime(now_ + 9 * 3600)
            sb = self.ws.setdefault("sales_bell", {})
            if kst_.tm_hour % 2 == 0 and kst_.tm_min >= 5 and now_ - sb.get("at", 0) > 100 * 60:
                posted = False
                try:
                    for line in (self.dir / "logs" / "app.jsonl").read_text(encoding="utf-8").splitlines()[-60:]:
                        r_ = json.loads(line)
                        if r_.get("ts", 0) >= now_ - 100 * 60 and "[판매 보고" in str(r_.get("said_first") or ""):
                            posted = True
                except (OSError, ValueError):
                    pass
                sb["at"] = now_
                if not posted:
                    self.tell_agent("[운영 알림] 판매 보고 시간입니다. state/sales_report.txt 내용을 한 글자도 바꾸지 말고 그대로 app_say 로 올려 주세요.")
        except Exception as e:  # noqa: BLE001
            print("sales_report", e, flush=True)
        try:                                             # user 11-26: neighbour referral credits (ops/referral.py), every 10 min
            import referral
            referral.build(self.cfg)
        except Exception as e:  # noqa: BLE001
            print("referral", e, flush=True)
        bm = self.ws.setdefault("board_model", {})
        if not (self.sd / "board_model.off").exists() and time.time() - bm.get("at", 0) >= 3 * 3600:  # user 11-26: board analyst, refit every 3 h; owner 11-29 16:10 retired it (marker file)
            bm["at"] = time.time()
            try:
                import board_model
                m = board_model.model(self.cfg)
                (self.sd / "board_model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                print("board_model", e, flush=True)
        ef = self.ws.setdefault("efficiency", {})
        if time.time() - ef.get("at", 0) >= 3600:           # owner 11-29 16:55: food efficiency vs SUNGJINHO, hourly row
            ef["at"] = time.time()
            try:
                import subprocess
                subprocess.run([sys.executable, "-I", str(Path(__file__).resolve().parent / "efficiency.py"), "--mark"],
                               cwd=str(self.cfg["dir"]), timeout=300, capture_output=True)
            except Exception as e:  # noqa: BLE001
                print("efficiency", e, flush=True)
        idk = self.ws.setdefault("infodesk", {})
        if time.time() - idk.get("at", 0) >= 1800:          # user 11-26: data products other shops may buy (ops/infodesk.py)
            idk["at"] = time.time()
            try:
                import infodesk
                infodesk.write(self.cfg)
            except Exception as e:  # noqa: BLE001
                print("infodesk", e, flush=True)

    def check_llm_raise(self):
        """User 11-26 22:20 KST raised the LLM caps for tonight's handler fixes ("한도 올려서 지금 바로 고쳐줘"); at
        ops/llm.json budget.raise.until (00:00 KST) the daily and client caps go back to the base values."""
        p = Path(__file__).resolve().parent / "llm.json"
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
            r = (c.get("budget") or {}).get("raise")
            if not r or time.time() < float(r.get("until") or 0) or self.dry:
                return
            c["budget"]["daily_usd"] = r.get("base_daily_usd", 35)
            for k, v in (r.get("base_clients") or {}).items():
                if k in c.get("clients", {}):
                    c["clients"][k]["daily_usd"] = v
            c["budget"].pop("raise", None)
            tmp = p.with_name(".llm.json.tmp")
            tmp.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(p)
            self.notify("llm_raise", "info", "LLM 한도 원래대로", f"하루 {c['budget']['daily_usd']} USD (어젯밤 올린 한도 종료)", repeat=3600)
        except Exception as e:  # noqa: BLE001
            print("llm_raise", e, flush=True)

    def refresh_clear_rate(self):
        """The clearance gate (a2a_price pr_clear) reads state/clear_rate.json, last written 11-25 20:13 by the agent's
        clear_rate tool (which counted only the last 500 ledger rows under one tunnel URL), so fresh A/B units were sold
        down to cost (audit 11-26 22:00). Every 10 minutes: {sku: {"sold6", "held"}} for every SKU we hold, with
        sold6 = max(our settles of it in 6 h, our settles of it in 24 h / 4)."""
        import market_db
        try:
            units = ((S.read_json(self.dir / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
            held = {}
            for u in units:
                held[u.get("sku")] = held.get(u.get("sku"), 0) + 1
            mine = set(S.read_json(self.sd / "status_state.json", {}).get("my_urls") or [])
            now = time.time()
            s6, s24 = {}, {}
            db = market_db.connect(self.cfg)
            try:
                for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - 86400,)):
                    d = json.loads(r["data"] or "null") or {}
                    if S.norm_url(d.get("shop")) in mine:
                        k = d.get("sku")
                        s24[k] = s24.get(k, 0) + 1
                        if r["ts"] >= now - 21600:
                            s6[k] = s6.get(k, 0) + 1
            finally:
                db.close()
            out = {k: {"sold6": max(s6.get(k, 0), round(s24.get(k, 0) / 4)), "held": n} for k, n in held.items() if k}
            if out and not self.dry:
                tmp = self.dir / "state" / ".clear_rate.json.tmp"
                tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.dir / "state" / "clear_rate.json")
        except Exception as e:  # noqa: BLE001
            print("clear_rate", e, flush=True)

    def check_infodesk_repost(self):
        """User 11-26 20:00 KST "포럼에도 계속 올려줘": the info desk notice again every params.infodesk.repost_hours
        (default 4), text from ops/infodesk_repost.py (approved notice + today's prices + one free line that changes).
        Only when params.infodesk.repost_approved (the user saw the text). The agent posts state/infodesk/forum_next.txt
        with forum_raw; we check the forum for it and ask again at most every 30 min."""
        cfgp = S.read_json(Path(__file__).resolve().parent / "params.json", {}).get("infodesk") or {}
        if not cfgp.get("repost_approved") or not (self.dir / "state" / "infodesk" / "launch.json").exists():
            return
        every = float(cfgp.get("repost_hours", 4)) * 3600
        st = self.ws.setdefault("infodesk_repost", {})
        _, posts, _ = S.fetch(f"{self.cfg['market']}/api/forum?role=shop&limit=100", timeout=20)
        mine = [x for x in posts or [] if isinstance(posts, list) and x.get("author") == self.cfg["name"]
                and ("정보 창구" in (x.get("text") or "") or "자료 팝니다" in (x.get("text") or ""))]
        last = max([x.get("ts") or 0 for x in mine] + [st.get("posted", 0), (S.read_json(self.dir / "state" / "infodesk" / "launch.json", {}) or {}).get("at", 0)])
        if mine and (mine[-1].get("ts") or 0) > st.get("posted", 0):
            st["posted"] = mine[-1].get("ts") or 0
            if st.get("asked", 0) and st["posted"] >= st["asked"] - 60:
                self.notify("infodesk:repost", "info", "정보 창구 글 다시 게시됨", f"포럼 글 #{mine[-1].get('id')}", repeat=3600)
        now = time.time()
        if now - last < every or now - st.get("asked", 0) < 1800:
            return
        # 11-26 22:50: the sign posts about every 5 min and the forum allows one post per author per 5 min, so a slot is
        # never free when we ask (22:46 and 22:47 got 429; the sign had posted at 22:43). Two steps: first hold the sign
        # for 15 min (state/forum_last.json "t" ahead), then, on a later round once 5 min have passed since our last post
        # of any kind, ask the agent: the slot is free and the sign is still held.
        own = [x.get("ts") or 0 for x in posts or [] if isinstance(posts, list) and x.get("author") == self.cfg["name"]]
        last_own = max(own or [0])
        if not st.get("hold_at") or now - st.get("hold_at", 0) > 1500:
            try:
                fl = S.read_json(self.dir / "state" / "forum_last.json", {}) or {}
                fl["t"] = max(float(fl.get("t") or 0), now + 600)
                tmp = self.dir / "state" / ".forum_last.json.tmp"
                tmp.write_text(json.dumps(fl, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.dir / "state" / "forum_last.json")
                st["hold_at"] = now
            except Exception as e:  # noqa: BLE001
                print("forum hold", e, flush=True)
            return
        if now < last_own + 310:
            return
        import infodesk_repost
        t = infodesk_repost.text(self.cfg)
        (self.dir / "state" / "infodesk" / "forum_next.txt").write_text(t, encoding="utf-8")
        st["asked"] = now
        st["hold_at"] = 0
        self.tell_agent("[사장 승인 게시] 지금 포럼 자리가 비어 있습니다(가게 안내 글은 잠시 멈춤). forum_raw 도구로 "
                        "path=state/infodesk/forum_next.txt 를 그대로 한 번만 올리세요(글은 고치지 마세요). 올렸으면 다시 올리지 마세요.")

    def check_infodesk_launch(self):
        """User 11-26 08:30: "도구 시험 통과하면 그 글 올려줘" (the text in state/infodesk/forum_post.txt, approved by the
        user). Ready = the agent's info desk tool (info_desk or a2a_info) has a passed forge test in logs/forge.jsonl after
        the approval. Then ask the agent to post the file as is, check the market forum for the post, write launch.json
        (the price ramp starts there) and push it to the phone. At most one post; once launch.json exists, nothing."""
        d = self.dir / "state" / "infodesk"
        if (d / "launch.json").exists():
            return
        il = self.ws.setdefault("infodesk_launch", {})
        approved = 1795677909                              # the user's go (11-26), tool tests before this do not count
        import market_db
        ok = [r for r in market_db.jsonl(self.dir / "logs" / "forge.jsonl")
              if r.get("passed") and str(r.get("tool")) in ("info_desk", "a2a_info") and r.get("ts", 0) >= approved]
        if not ok:
            return
        _, posts, _ = S.fetch(f"{self.cfg['market']}/api/forum?role=shop&limit=100", timeout=20)
        mine = [x for x in posts or [] if isinstance(posts, list) and x.get("author") == self.cfg["name"] and "정보 창구" in (x.get("text") or "")]
        if mine:
            x = mine[-1]
            (d / "launch.json").write_text(json.dumps({"at": x["ts"], "post": x["id"], "tool": ok[-1]["tool"]}, ensure_ascii=False) + "\n", encoding="utf-8")
            self.notify("infodesk:launch", "warn", "정보 창구 글 게시됨", f"포럼 글 #{x['id']} · 도구 {ok[-1]['tool']} 시험 통과 · 가격은 오늘부터 하루 10%씩 오름", repeat=10 ** 9)
            return
        if time.time() - il.get("asked", 0) >= 1800:       # ask again every 30 min until the post shows on the forum
            il["asked"] = time.time()
            self.tell_agent("[사장 승인 게시] 정보 창구 도구 시험이 통과했습니다. forum_post 도구로 state/infodesk/forum_post.txt 내용을 "
                            "한 글자도 고치지 말고 그대로 한 번만 올리세요(5분 간격 규칙 안에서). 이미 올렸으면 다시 올리지 마세요.")

    def hourly_deals(self, t0, t1):
        """{shop: deals} settled in [t0, t1)."""
        import market_db
        db = market_db.connect(self.cfg)
        try:
            mine = set(S.read_json(self.sd / "status_state.json", {}).get("my_urls") or [])
            names = {}
            for r in db.execute("select data from ledger where kind='join'"):
                d = json.loads(r["data"] or "null") or {}
                if d.get("role") == "shop" and d.get("url"):
                    names[S.norm_url(d["url"])] = d.get("name")
            n = {}
            for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=? and ts<?", (t0, t1)):
                d = json.loads(r["data"] or "null") or {}
                u = S.norm_url(d.get("shop"))
                w = self.cfg["name"] if u in mine else names.get(u)
                n[w] = n.get(w, 0) + 1
            return n
        finally:
            db.close()

    def check_refunds_due(self):
        """Customer payments that never became a sale (ops/autorefund.py, chain scan, 30 min grace) are alerted to the owner
        for approval (12-01: a fully automatic send was declined by the agent's guideline, which needs an owner "[사장 승인]"
        message per payment). Payments over PER_TX_MAX or past DAY_MAX stay "held" and are alerted separately."""
        try:
            import autorefund
            autorefund.scan(self.cfg)
            due = autorefund.due(self.cfg)
            st = autorefund._state(self.cfg)
            held = {h: v for h, v in (st.get("tx") or {}).items() if v.get("status") == "held"}
            if held:
                seen_h = self.ws.setdefault("refund_held_told", [])
                new_h = [h for h in held if h not in seen_h]
                if new_h:
                    lines = " · ".join(f"{v['credits']:,} ({v['from'][:8]}…)" for v in held.values())
                    self.notify("refund_held:" + new_h[0], "warn", f"환불 한도 초과 {len(held)}건",
                                f"한도(건당 {autorefund.PER_TX_MAX:,}, 하루 {autorefund.DAY_MAX:,})를 넘어 자동 환불하지 않았습니다: {lines}", repeat=10 ** 9)
                    seen_h.extend(new_h)
            if not due:
                return
            # 12-01: the agent's guideline sends credits only on an owner "[사장 승인]" message naming payer and amount, so
            # due refunds are alerted for the owner's approval (sending them under the owner's tag was refused)
            total = sum(v["credits"] for v in due.values())
            lines = " · ".join(f"{v['credits']:,} ({v['from'][:8]}…)" for v in list(due.values())[:5])
            self.alert("refund_due", "warn", f"환불 대기 {len(due)}건, 합계 {total:,}: 판매로 처리되지 않은 손님 결제 → 승인하면 돌려줌 ({lines})", push=False)
            seen = self.ws.setdefault("refund_due_told", [])
            new = [h for h in due if h not in seen]
            if new:
                self.notify("refund:" + new[0], "warn", f"환불 대기 {len(due)}건 · {total:,} 크레딧",
                            f"판매로 처리되지 않은 손님 결제입니다. 돌려주려면 승인해 주세요. {lines}", repeat=10 ** 9)
                seen.extend(new)
                del seen[:-200]
        except Exception as e:  # noqa: BLE001
            print("refunds_due", e, flush=True)

    def check_stock_plan(self):
        """User 11-26: stock cost down in steps (params.stock_plan): 1.2 M -> 0.9 M now, 0.6 M after 3 h if our 1 h deals
        held the top rival's every full hour; back to the old ceiling after 2 hours behind in a row."""
        OPS = Path(__file__).resolve().parent
        P = S.read_json(OPS / "params.json", {})
        sp = P.get("stock_plan") or {}
        if not sp.get("start") or sp.get("ended"):
            return
        now = time.time()
        hours = int((now - sp["start"]) // 3600)
        behind = []
        for h in range(hours):
            n = self.hourly_deals(sp["start"] + h * 3600, sp["start"] + (h + 1) * 3600)
            ours = n.pop(self.cfg["name"], 0)
            behind.append(ours < max(n.values() or [0]))
        why = None
        if any(a and b for a, b in zip(behind, behind[1:])):
            P["stock"]["ceiling"] = (sp.get("old") or {}).get("ceiling", 1200000)
            sp["ended"] = int(now)
            why = f"우리 1시간 거래가 2시간 연속 1위 경쟁 가게보다 적음 → 재고 상한 원래대로 {P['stock']['ceiling']:,} (시간별 뒤짐 {behind})"
        elif sp.get("step", 0) == 0 and hours >= 3 and not any(behind[:3]) and now >= float(sp.get("paused_until") or 0):
            P["stock"]["ceiling"] = sp["steps"][1]
            sp["step"] = 1
            why = f"3시간 동안 거래 유지 → 재고 상한 2단계 {sp['steps'][1]:,}"
        if not why:
            return
        sp["last"] = why
        P["stock_plan"] = sp
        tmp = OPS / "params.json.tmp"
        tmp.write_text(json.dumps(P, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(OPS / "params.json")
        with open(self.dir / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"path": "stock.ceiling", "new": P["stock"]["ceiling"], "role": "operator", "ts": int(now), "why": why}, ensure_ascii=False) + "\n")
        self.notify("stock_plan", "info", "재고 단계 조정", why)

    def check_price_test(self):
        """User 11-26 07:40 price A/B (params.price_test): level +0.05, half the customers keep the old prices. Revert
        to the old level if our 1 h deals are below the top rival's in two consecutive full hours since the start; after
        6 h turn the arms off (arm_gap 0) and keep the level the pricer chose."""
        OPS = Path(__file__).resolve().parent
        P = S.read_json(OPS / "params.json", {})
        pt = P.get("price_test") or {}
        if not pt.get("start") or pt.get("ended"):
            return
        now = time.time()
        hours = int((now - pt["start"]) // 3600)
        behind = []
        for h in range(hours):
            n = self.hourly_deals(pt["start"] + h * 3600, pt["start"] + (h + 1) * 3600)
            ours = n.pop(self.cfg["name"], 0)
            behind.append(ours < max(n.values() or [0]))
        lose = any(a and b for a, b in zip(behind, behind[1:]))
        if not lose and now - pt["start"] < 6 * 3600:
            return
        old = pt.get("old") or {}
        if lose:
            for g in ("fresh", "long_life", "goods"):
                if isinstance(old.get(g), dict):
                    P["price"][g] = old[g]
            P["price"]["match_over"] = 0.0                # option 2 off too: back to just under the cheapest rival
            why = f"우리 1시간 거래가 2시간 연속 1위 경쟁 가게보다 적음 → 이전 가격으로 되돌림 (시간별 뒤짐: {behind})"
        else:
            why = f"6시간 종료: A/B 끔, 가격 수준은 pricer가 정한 값 유지 (시간별 뒤짐: {behind})"
        P["price"]["arm_gap"] = 0.0
        pt.update(ended=int(now), result=why)
        P["price_test"] = pt
        tmp = OPS / "params.json.tmp"
        tmp.write_text(json.dumps(P, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(OPS / "params.json")
        with open(self.dir / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"path": "price_test", "old": "running", "new": "ended", "role": "operator", "ts": int(now), "why": why}, ensure_ascii=False) + "\n")
        self.notify("price_test", "info", "가격 A/B 종료", why)

    def check_infodesk_contacts(self):
        """User 11-26: when another shop contacts the info desk or pays for a product, push it to the phone (ntfy).
        The agent's info desk tool appends to state/infodesk/contacts.jsonl and sales.jsonl (task #258)."""
        ic = self.ws.setdefault("infodesk_seen", {})
        d = self.dir / "state" / "infodesk"
        import market_db
        # a shop we wrote to may answer later in a message of its own (the owner's view takes time): every message
        # (state/requests.jsonl, who + text) from a shop in early_offer.json "sent" becomes a contact line
        eo = S.read_json(d / "early_offer.json", {}) or {}
        sent = dict(eo.get("sent") or {})
        db0 = market_db.connect(self.cfg)
        try:                                             # every shop on the market: a forum reader may write first
            for r in db0.execute("select data from ledger where kind='join'"):
                j = json.loads(r["data"] or "null") or {}
                if j.get("role") == "shop" and j.get("name") and j.get("name") != self.cfg["name"]:
                    sent.setdefault(j["name"], 0)
        finally:
            db0.close()
        if sent:
            last = float(ic.get("req_t", 0)) or time.time() - 600
            newest = last
            for r in market_db.jsonl(self.dir / "state" / "requests.jsonl")[-400:]:
                tt = float(r.get("t") or 0)
                if tt <= last:
                    continue
                newest = max(newest, tt)
                if r.get("who") in sent and tt > sent[r["who"]]:
                    with open(d / "contacts.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps({"t": int(tt), "shop": r["who"], "text": str(r.get("text"))[:500], "via": "message to us"}, ensure_ascii=False) + "\n")
            ic["req_t"] = newest
        for fname, label in (("contacts.jsonl", "정보 창구 연락"), ("sales.jsonl", "정보 판매")):
            rows = market_db.jsonl(d / fname)
            seen = int(ic.get(fname, 0))
            for r in rows[seen:]:
                # user 11-26: ntfy only for an owner's answer (a later message of the shop's own) and for sales; the
                # instant answers to our offer (mostly the shops' code) stay in the app's info desk card
                if fname == "contacts.jsonl" and r.get("via") == "outreach reply":
                    seen += 1
                    continue
                who = r.get("shop") or r.get("buyer") or r.get("from") or "?"
                what = r.get("product") or r.get("text") or ""
                extra = f" · {int(r.get('credits')):,} 크레딧 · tx {str(r.get('tx'))[:12]}" if r.get("credits") else ""
                self.notify(f"infodesk:{fname}:{seen}", "warn", f"{label}: {who}", f"{str(what)[:160]}{extra}", repeat=10 ** 9)
                seen += 1
            ic[fname] = seen

    def rank_exp_step(self):
        """User 11-26: 3 h into the rank experiment, lower stock.ceiling 1.2 M -> 1.0 M (storage 0.5 %/h of cost) if our
        1 h deals held at least the top rival's in every rank_track row since the start; otherwise leave it and say why."""
        OPS = Path(__file__).resolve().parent
        P = S.read_json(OPS / "params.json", {})
        ex = P.get("rank_exp") or {}
        if not ex.get("start") or ex.get("ceiling_step") or time.time() < ex["start"] + 3 * 3600:
            return
        import market_db
        db = market_db.connect(self.cfg)
        try:
            mine = set(S.read_json(self.sd / "status_state.json", {}).get("my_urls") or [])
            names = {}
            for r in db.execute("select data from ledger where kind='join'"):
                d = json.loads(r["data"] or "null") or {}
                if d.get("role") == "shop" and d.get("url"):
                    names[S.norm_url(d["url"])] = d.get("name")
            held = True
            for h in range(3):
                t1 = ex["start"] + (h + 1) * 3600
                n = {}
                for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=? and ts<?", (t1 - 3600, t1)):
                    d = json.loads(r["data"] or "null") or {}
                    u = S.norm_url(d.get("shop"))
                    w = self.cfg["name"] if u in mine else names.get(u)
                    n[w] = n.get(w, 0) + 1
                ours = n.pop(self.cfg["name"], 0)
                if ours < max(n.values() or [0]):
                    held = False
        finally:
            db.close()
        old = (P.get("stock") or {}).get("ceiling")
        if held and old and old > 1000000:
            P["stock"]["ceiling"] = 1000000
            ex["ceiling_step"] = {"at": int(time.time()), "from": old, "to": 1000000, "why": "1 h deals held the lead for 3 h"}
            with open(self.dir / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"path": "stock.ceiling", "old": old, "new": 1000000, "role": "operator", "ts": int(time.time()),
                                    "why": "user 11-26 rank experiment step: storage costs 0.5 %/h of stock cost; sales held 3 h"}, ensure_ascii=False) + "\n")
        else:
            ex["ceiling_step"] = {"at": int(time.time()), "skipped": True, "why": "1 h deals fell below the top rival in the first 3 h" if not held else "ceiling already <= 1.0 M"}
        P["rank_exp"] = ex
        tmp = OPS / "params.json.tmp"
        tmp.write_text(json.dumps(P, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(OPS / "params.json")
        self.notify("rank_exp", "info", "순위 실험 3시간", f"재고 상한 {'1.2M→1.0M' if held else '유지'} ({ex['ceiling_step']['why']})")

    def check_findings(self):
        """Every 10 minutes the detectors (ops/detect.py): the hand investigations of 11-24/25 as code. A crit or warn
        finding that names a task becomes a task for the agent (ops/tasks.py, followed until its check passes); a new
        crit finding wakes the auditor, who reads all findings and decides the params."""
        fd = self.ws.setdefault("findings", {})
        if time.time() - fd.get("at", 0) < 600:
            return
        fd["at"] = time.time()
        import detect
        import tasks
        ctx = []
        r = detect.run(self.cfg, ctx)
        try:                                             # the operating system itself (ops/selfcheck.py)
            import selfcheck
            sc = selfcheck.run(self.cfg, self.ws)
            r["findings"] = sorted(r["findings"] + sc["findings"], key=lambda f: detect.ORDER.get(f["severity"], 3))
            if sc.get("direct") and not self.dry:        # owner 12-01: A and B only; a setting that lets C in goes back at once
                fd["no_c_fixed"] = [d["path"] for d in selfcheck.apply_direct(self.cfg, sc["direct"])][-6:]
            if sc["fixes"] and not self.dry:
                import brain
                done = brain.apply_params(self.cfg, "operator", sc["fixes"], False)
                fd["selfcheck_fixed"] = [d for d in done if "new" in d][-6:]
                if fd["selfcheck_fixed"]:                # a role's change was put back: the reviewer explains it to the strategist
                    bs = self.sd / "brain_state.json"
                    b = S.read_json(bs, {})
                    b["reviewer_wake"] = "selfcheck가 되돌림: " + ", ".join(d["path"] for d in fd["selfcheck_fixed"])
                    S.write_json_atomic(bs, b)
            if any(f["id"] == "system:heavy_stuck" for f in sc["findings"]) and not self.dry:
                import escalate
                escalate.down("selfcheck: 2시간 넘게 무거운 모델 (계속 켜진 경보) → 일상 모델로, 다음 실제 사건 때 다시 올림")
        except Exception as e:  # noqa: BLE001
            r["errors"].append(f"selfcheck: {type(e).__name__}: {e}")
        S.write_json_atomic(self.sd / "findings.json", r)
        try:
            self.goals(ctx[0], r["findings"])
        except Exception as e:  # noqa: BLE001
            fd["goal_error"] = f"{type(e).__name__}: {e}"[:200]
        try:                                             # A/B tests: switch hours, evaluate, adopt or drop (ops/experiments.py)
            import experiments
            if not self.dry:
                for dcs in experiments.step(self.cfg, ctx[0]):
                    self.alert(f"exp:{dcs['name']}", "info", f"A/B 결과: {dcs['path']} → {'B 채택' if dcs['verdict'] == 'adopt' else 'A 유지'} ({dcs['final']})", push=True)
        except Exception as e:  # noqa: BLE001
            fd["experiments_error"] = f"{type(e).__name__}: {e}"[:200]
        try:                                             # safety lines: trials of role changes and the circuit breaker
            import guard
            if not self.dry:
                guard.trials(self.cfg, ctx[0])
                trip = guard.breaker(self.cfg, ctx[0])
                if trip:
                    self.alert("guard_trip", "crit", trip)
                    self.wake_auditor(trip[:160])
                    bs = self.sd / "brain_state.json"
                    b = S.read_json(bs, {})
                    b["investigate_now"] = trip[:200]
                    S.write_json_atomic(bs, b)
        except Exception as e:  # noqa: BLE001
            fd["guard_error"] = f"{type(e).__name__}: {e}"[:200]
        seen = fd.setdefault("seen", {})
        now = time.time()
        ids = {f["id"] for f in r["findings"]}
        new_crit = [f for f in r["findings"] if f["severity"] == "crit" and f["id"] not in seen]
        for f in r["findings"]:
            seen.setdefault(f["id"], now)
        for k in list(seen):
            if k not in ids and now - seen[k] > 1800:          # gone for good: a return is new again
                seen.pop(k)
        opened = 0
        # 11-26 22:35 (audit): forum findings asked the agent to write its own forum replies or to post every 5 minutes, which
        # breaks the owner's rule that no forum text goes out unseen (it tried at 21:11; only a 429 stopped it), and woke it
        # 14 times to refuse. price_gap tasks made the agent cap quotes at the latest single rival sale (a2a_price v10, a
        # margin leak; price was not the share problem). Both stay alerts and findings, not agent tasks.
        # 11-28 (owner away): restock_blocked told the agent to buy "outside the budget" for a line it could not name
        # ("? 0/8개"); complaints asked it to find why payments were refused - every checkout we issue verifies against
        # our wallet (operator check 11-28), so there is nothing in our tools to fix. Alerts only.
        no_task = ("forum", "price_gap", "restock_blocked", "complaints")
        for f in r["findings"]:
            act = f.get("action") or {}
            if str(f.get("id", "")).startswith(no_task):
                act = {}
            if f["severity"] in ("crit", "warn") and act.get("kind") == "task" and not self.dry and opened < 2:
                t = act["task"]
                before = len(tasks.load(self.cfg))
                tasks.add(self.cfg, t["text"], t.get("check", "manual"), t.get("args"), by=f"detect:{f['id']}",
                          tell=lambda m: self.tell_agent(m))
                opened += len(tasks.load(self.cfg)) > before
            if f["severity"] == "crit":
                self.alert(f"finding:{f['id']}", "warn", f"{f['title']} → {f.get('cause') or ''}"[:200], push=False)
        fd["last"] = {"at": int(now), "n": len(r["findings"]), "crit": [f["id"] for f in r["findings"] if f["severity"] == "crit"],
                      "errors": r["errors"]}
        if new_crit:
            self.wake_auditor("새 발견: " + "; ".join(f["title"] for f in new_crit)[:160])

    def goals(self, ctx, findings):
        """The scorecard (ops/scorecard.py): user goals in numbers. A goal missed for GOAL_GRACE wakes its owner role
        (auditor: tactics, strategist: direction; "tasks" goals are followed by ops/tasks.py) and alerts the person,
        at most once per 2 hours per goal."""
        import scorecard
        prev = S.read_json(self.sd / "scorecard.json", {}) or {}
        sc = scorecard.build(ctx, findings, prev)
        S.write_json_atomic(self.sd / "scorecard.json", sc)
        gs = self.ws.setdefault("goals", {})
        now = time.time()
        late = [i for i in sc["items"] if not i["ok"] and i.get("missed_since") and now - i["missed_since"] >= scorecard.GOAL_GRACE]
        for i in late:
            if now - gs.get(i["key"], 0) < 2 * 3600:
                continue
            gs[i["key"]] = now
            text = f"목표 미달 {(now - i['missed_since']) / 60:.0f}분: {i['label']} {i['value']} (목표 {i['target']}) {i.get('note') or ''}"
            self.alert(f"goal:{i['key']}", "warn", text + f" → {i['owner']}가 대응")
            if i["owner"] == "auditor":
                self.wake_auditor(text[:160])
            elif i["owner"] == "strategist":
                bs = self.sd / "brain_state.json"
                b = S.read_json(bs, {})
                if now - b.get("strategist_at", 0) < 3 * 3600:  # slow goals (cash rank) must not wake Opus over and over
                    continue
                b["strategist_at"] = min(b.get("strategist_at", 0), now - 6 * 3600 + 1800)   # runs within 30 min
                b["wake_reason"] = text[:200]
                S.write_json_atomic(bs, b)
        self.ws.setdefault("findings", {})["goals"] = f"{sc['met']}/{sc['total']}"

    def check_tasks(self):
        """Every 10 minutes: close tasks whose check passed, tell the agent again about the ones still open."""
        tk = self.ws.setdefault("tasks", {})
        if time.time() - tk.get("at", 0) < 600:
            return
        tk["at"] = time.time()
        import escalate
        import tasks
        tk["last"] = tasks.follow(self.cfg, self.ws, tell=lambda m: self.tell_agent(m), escalate=lambda w: escalate.up(w),
                                  alert=lambda k, lvl, t: self.alert(k, lvl, t))
        # 11-26 (owner: the light model does not carry out big strategy): tool and code tasks wait for a heavy work slot,
        # 40 minutes at most every 3 hours, oldest first
        # 11-26 22:20 (audit): the slot named #162/#163/#197 (done, or not tool work) by id only, every time, while the owner's
        # tool tasks starved. Order: the owner's ('[사장' text) oldest first, then other operator tasks, then the investigator's
        # (they can contradict the owner, #325); never the director's. Two per slot, sent with their full text. A new owner
        # tool task (< 15 min) opens a slot at once when none ran in the last 40 min.
        tool = [t for t in tasks.summary(self.cfg)["open"]
                if tasks.TOOL_RE.search(str(t.get("text"))) and t.get("by") != "director"]
        rank = lambda t: (0 if str(t.get("text", "")).startswith("[사장") else 1 if t.get("by") == "operator" else 2, t.get("created") or 0)
        tool.sort(key=rank)
        now = time.time()
        fresh_owner = any(str(t.get("text", "")).startswith("[사장") and now - (t.get("created") or 0) < 900 for t in tool)
        # 11-26 22:55 (audit): owner tool tasks needed 3-4 slots tonight but a slot reopened early only for a task under
        # 15 min old. Any open owner tool task now reopens a slot 40 min after the last one, unless the proxy is
        # downgrading the agent (slots on the downgraded model shipped the 18:20 and 18:36 regressions).
        owner_open = any(str(t.get("text", "")).startswith("[사장") for t in tool)
        downgraded = False
        try:
            import market_db
            for x in reversed(market_db.jsonl(self.dir / "logs" / "llm_usage.jsonl")[-40:]):
                if x.get("client") == "agent" and float(x.get("ts") or 0) >= now - 900:
                    downgraded = bool(x.get("downgraded"))
                    break
        except Exception:  # noqa: BLE001
            pass
        tk["slot_wait"] = bool(owner_open and downgraded)
        due = now - tk.get("slot_at", 0) >= 3 * 3600 or ((fresh_owner or owner_open) and now - tk.get("slot_at", 0) >= 2400 and not downgraded)
        # 11-27 (owner: "필요한지 SONNET이 판단하고 필요하면 OPUS를 호출"): in request mode the light model asks for the
        # heavy one with an app line "[Opus 요청] #<task id> <why>"; a slot opens only on such a request (or the owner's
        # grant_now, or a task starving 3 h) and only inside the guards: today's spend + reserve under the daily budget,
        # 60 min since the last slot, not 02-08 KST, the named task open.
        esc = ((json.loads((self.dir / "ops" / "params.json").read_text(encoding="utf-8")) or {}).get("escalation") or {})
        if esc.get("mode") == "request":
            due, why_req = False, ""
            req = None
            for x in reversed(market_db.jsonl(self.dir / "logs" / "app.jsonl")[-80:]):
                said = str(x.get("said_first") or x.get("text") or "")
                if float(x.get("ts") or 0) > tk.get("req_seen", 0) and said.startswith("[Opus 요청]"):
                    req = x
                    break
            kst_h = time.gmtime(now + 9 * 3600).tm_hour
            nb = esc.get("night_block") or [2, 8]
            night = nb[0] <= kst_h < nb[1]
            spent = 0.0
            day0 = now - ((now + 9 * 3600) % 86400)
            for x in market_db.jsonl(self.dir / "logs" / "llm_usage.jsonl")[-4000:]:
                if float(x.get("ts") or 0) >= day0:
                    spent += float(x.get("cost_usd") or x.get("usd") or 0)
            import llm_pace                                  # 11-28: the pace to the close, not a fixed daily figure
            budget_ok = llm_pace.heavy_ok(now) and spent + float(esc.get("reserve_usd", 5)) <= float(esc.get("daily_usd", 33.33))
            gap_ok = now - tk.get("slot_end", 0) >= float(esc.get("min_gap_min", 60)) * 60
            starving = owner_open and now - tk.get("slot_at", 0) >= float(esc.get("starve_h", 3)) * 3600
            grant = float(esc.get("grant_now") or 0) > tk.get("grant_seen", 0)
            open_ids = {t["id"] for t in tool}
            named = []
            if req:
                tk["req_seen"] = float(req.get("ts") or now)
                import re as _re
                named = [int(n) for n in _re.findall(r"#(\d+)", str(req.get("said_first") or req.get("text") or "")) if int(n) in open_ids]
            if grant:
                tk["grant_seen"] = float(esc["grant_now"])
                due, why_req = True, "사장 승인"
            elif not night and budget_ok and gap_ok and (named or starving):
                due, why_req = True, ("Sonnet 요청 " + ", ".join(f"#{n}" for n in named)) if named else "3시간 대기"
                if named:
                    tool = [t for t in tool if t["id"] in named] + [t for t in tool if t["id"] not in named]
            elif req:
                self.alert("opus_denied", "info", f"Opus 요청 보류: {'새벽' if night else ''}{'' if budget_ok else f'오늘 ${spent:.1f} 사용'}"
                           f"{'' if gap_ok else ' 마지막 작업시간 60분 전'}{'' if named else ' 열린 작업 번호 없음'}", push=False)
            tk["esc_last"] = {"ts": int(now), "spent": round(spent, 2), "night": night, "budget_ok": budget_ok, "gap_ok": gap_ok,
                              "req": bool(req), "named": named, "due": due, "why": why_req}
            if due:
                tk["slot_end"] = now + float(esc.get("slot_min", 40)) * 60
        if tool and due and not self.dry:
            tk["slot_at"] = now
            pick = tool[:2]
            ids = ", ".join(f"#{t['id']}" for t in pick)
            # 12-06 owner "2번도 해버려" (run task #520 today, over the day's pace): a slot opened by the owner's grant
            # (params.escalation.grant_now) is the owner's spend, so it is not held back by the budget pace
            src_ = "owner" if (tk.get("esc_last") or {}).get("why") == "사장 승인" and (tk.get("esc_last") or {}).get("ts", 0) >= int(now) - 5 else "slot"
            if escalate.up(f"도구 과제 작업 시간 (40분): {ids}. 순서대로, 테스트 후 적용", minutes=40, source=src_).get("denied"):
                return                                       # no heavy model (budget pace): the tasks wait, nothing is sent
            full = {t["id"]: t for t in tasks.load(self.cfg)}
            body = "\n\n".join(tasks.task_message(full.get(t["id"], t)) for t in pick)
            self.tell_agent(f"[운영 작업시간] 지금부터 40분은 무거운 모델입니다. 아래 도구 과제를 순서대로 처리하고, 끝나면 결과를 한 줄로 알려 주세요.\n\n{body}")

    def check_phrases(self):
        """11-27 (owner: "이런 문제가 없도록"): ask our handler the way customers do (ops/phrase_test.py) every 30 minutes
        and right after a handler tool is forged. Failures become one owner-level task with the failing phrases (check
        phrases_ok); a drop of 2+ passes right after a forge is critical: the agent is told to roll that tool back now."""
        ph = self.ws.setdefault("phrases", {})
        now = time.time()
        port = self.run.get("port")
        if not port or self.dry:
            return
        # any tool except the restock/forum/pulse ones may change answers (11-27: patch_partial changed the handler)
        skip_ = {"restock", "a2a_forum", "pulse", "forum_post", "forum_raw", "forum_reply", "refund", "chain_check", "fetch"}
        newest = max((p_.stat().st_mtime for p_ in (self.dir / "tools").glob("*/forge.json") if p_.parent.name not in skip_), default=0)
        forged = newest > ph.get("forge_seen", 0)
        # 12-05: params.probes.phrase_every_s (default 1800). The 33 sentences every 30 min were 80% of the 1,978
        # messages a day we write to our own shop; the routine model (Haiku) changes no tool, so between forges a
        # slower round loses nothing, and from kit v5.2 on every such message is also reported to the market's talk feed
        if not forged and now - ph.get("at", 0) < probe_cfg()["phrase_every_s"]:
            return
        if forged and now - newest < 60:                # let the new version settle a minute
            return
        ph["at"], ph["forge_seen"] = now, newest
        import phrase_test
        import tasks
        r = phrase_test.run(self.cfg, port)
        prev = ph.get("passed")
        ph.update(passed=r["passed"], total=r["total"])
        bad = [c for c in r["cases"] if not c["ok"]]
        regress = forged and prev is not None and r["passed"] <= prev - 2

        def hard_(cs):
            # 12-12: "'계란' 없는데 다른 상품을 1번 주문서로" only happens while that item is off the shelf (open tasks #555,
            # #568) and a slow answer is no tool bug: patch_573 fell 29 -> 24 on five such cases 40 s before a supply
            # window and was rolled back, correct. A rollback is ordered only when the other failures rose by 2+.
            return [c for c in cs if any(not str(y).startswith("느림") and "없는데 다른 상품" not in str(y) for y in c["why"])]
        hard_prev = int(ph.get("hard") or 0)
        ph["hard"] = len(hard_(bad))
        if regress and ph["hard"] < hard_prev + 2:
            regress = False
            ph["stock_only"] = {"at": int(now), "prev": prev, "passed": r["passed"], "hard": ph["hard"], "hard_prev": hard_prev}
        if regress:
            # 11-28: ask the failing sentences once more before ordering a rollback (a unit on hold or one slow answer
            # fails a case by chance; a rollback order on the light model cannot even be carried out)
            again = phrase_test.run(self.cfg, port, only=[c["q"] for c in bad])
            still = {c["q"] for c in again["cases"] if not c["ok"]}
            ph["confirm"] = {"at": int(now), "first": len(bad), "still": len(still)}
            if len(still) < 2:
                regress = False
                bad = [c for c in bad if c["q"] in still]
                ph["passed"] = r["total"] - len(bad)
        if regress:
            self.alert("phrases_regress", "crit", f"응대 도구를 고친 뒤 손님 말투 시험이 {prev} → {r['passed']}/{r['total']}로 떨어짐 → 직전 판으로 되돌리라고 지시", push=True)
            self.tell_agent("[운영 감시 · 긴급] 방금 반영한 응대 도구 뒤 손님 말투 시험이 "
                            f"{prev} → {r['passed']}/{r['total']}로 떨어졌습니다. 그 도구를 지금 직전 판으로 되돌리세요(tools/.deprecated). "
                            "실패: " + " / ".join(f"'{c['q']}': {', '.join(c['why'])}" for c in bad[:5]))
        # 11-28: a slow answer alone (one 6 s reply) is not a tool bug, and the automatic task no longer carries the
        # owner's mark ("[사장"): it must not outrank the owner's own tasks or open a heavy slot as a starving owner task
        wrong = [c for c in bad if any(not str(y).startswith("느림") for y in c["why"])]
        if wrong:
            text = ("[운영 감시 · 손님 말투 시험 실패, 자동] ops/phrase_test.py 가 손님처럼 물었을 때 틀린 답: "
                    + " / ".join(f"'{c['q']}' → {', '.join(c['why'])} (답: {c.get('said', '')[:80]})" for c in wrong[:6])
                    + ". 각 문장을 응대 도구 시험에 넣고 고치세요. 확인: 다음 손님 말투 시험 전부 통과.")
            tasks.add(self.cfg, text, "phrases_ok", {}, by="operator", tell=lambda m: self.tell_agent(m))
        if bad:
            self.alert("phrases_fail", "warn", f"손님 말투 시험 {r['passed']}/{r['total']}: " + "; ".join(c["q"] for c in bad[:4]), push=False)

    def check_card(self):
        """Every 30 minutes rewrite the card description from the ledger and our shelf (ops/card.py): the staples we
        hold that sell most, and a rank claim only while it is true."""
        cc = self.ws.setdefault("card", {})
        if time.time() - cc.get("at", 0) < 1800:
            return
        cc["at"] = time.time()
        import card
        out = card.describe(self.cfg)
        changed = False if self.dry else card.write(self.cfg, out["description"])
        cc["last"] = {"ts": int(time.time()), "changed": changed, "description": out["description"][:300]}

    def check_wallet(self):
        """Every 10 minutes: the wallet on chain against the ledger (ops/market_db.py reconcile). Money that arrived
        without a sale, or left without a lot, twice in a row with the same amount, is told."""
        import market_db
        wc = self.ws.setdefault("wallet_check", {})
        if time.time() - wc.get("at", 0) < 600:
            if wc.get("text"):
                self.alert("wallet_mismatch", "crit", wc["text"])
            return
        wc["at"] = time.time()
        r = market_db.reconcile(self.cfg)
        if not r:
            return
        S.write_json_atomic(self.sd / "reconcile.json", r)
        same = abs(r["surplus"]) >= 300 and abs(r["surplus"] - wc.get("last", 0)) < 50
        wc["last"] = r["surplus"]
        wc["text"] = None
        if same and r["surplus"] > 0:
            wc["text"] = (f"지갑에 판매 기록 없는 돈 {r['surplus']:,} 크레딧이 들어와 있음 (손님이 이미 팔린 물건의 주문서로 결제했을 수 있음) "
                          "→ 장부와 체인을 확인하고, 맞으면 그 손님에게 돌려주기를 사용자와 정함 (RUNBOOK 5장)")
        elif same:
            wc["text"] = (f"지갑에서 장부에 없는 돈 {-r['surplus']:,} 크레딧이 나감 → logs/agent-kit.log 의 'sent ... tOKRW' 줄과 "
                          "tools/ 의 pay 권한을 확인 (RUNBOOK 5장 '프롬프트 주입')")
        if wc["text"]:
            self.alert("wallet_mismatch", "crit", wc["text"])

    def check_wallet_disk(self, status):
        b = (status.get("wallets") or {}).get("buyer_tokrw")
        buyer_role = "[market] buyer joined" in S.tail_text(self.dir / "logs" / "agent-kit.log", 400_000)
        if isinstance(b, (int, float)) and self.ws.get("market_open_seen") and buyer_role:   # kit v5.1: a shop only
            if b < 100:
                self.alert("buyer_funds", "warn", f"구매 지갑 {b:,.1f} tOKRW: 다른 에이전트에게서 살 수 없음 → "
                           "https://faucet.maroo.io 에서 직접 충전 (캡차, 1회 5,000, 10,000까지)")
            elif b < 1000:
                self.alert("buyer_funds", "info", f"구매 지갑 {b:,.0f} tOKRW로 줄어듦 → 시간 날 때 faucet 충전", push=False)
        free = shutil.disk_usage(self.dir).free
        if free < 500 * 2 ** 20:
            self.alert("disk", "crit", f"디스크 여유 {free / 2 ** 30:.2f} GB → 로그가 못 쌓임. 큰 파일 정리")
        elif free < 2 * 2 ** 30:
            self.alert("disk", "warn", f"디스크 여유 {free / 2 ** 30:.1f} GB")

    # --- upkeep

    def archive_rotated_log(self):
        old = self.dir / "logs" / "agent-kit.log.1"
        try:
            st = old.stat()
        except OSError:
            return
        ident = f"{st.st_ino}:{st.st_size}:{int(st.st_mtime)}"
        done = self.ws.setdefault("archived", [])
        if ident in done:
            return
        arch = self.dir / "logs" / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        dest = arch / f"agent-kit.{time.strftime('%Y%m%d-%H%M%S', time.localtime(st.st_mtime))}.log.gz"
        if not dest.exists():
            with open(old, "rb") as src, gzip.open(dest, "wb", compresslevel=6) as out:
                shutil.copyfileobj(src, out)
        done.append(ident)
        del done[:-50]
        self.alert("archived", "info", f"회전된 agent-kit.log.1 을 {dest.relative_to(self.dir)} 로 보관", push=False)

    @staticmethod
    def parent(pid):
        try:
            return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return None

    @staticmethod
    def is_kit(pid):
        try:
            args = [a.decode("utf-8", "replace") for a in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0") if a]
        except OSError:
            return False
        return any(a.endswith("agent_kit.py") for a in args) and "run" in args

    def tidy_tunnels(self):
        """The kit cannot stop the cloudflared it started (it signals a process group the tunnel is not the leader of),
        so a replaced or orphaned tunnel keeps running. Per port: of our kit's tunnels keep the newest, and end orphans
        (their kit is gone); after 5 minutes. A tunnel whose parent is another kit (another folder, e.g. a rehearsal
        on the same port) is that kit's and is left alone."""
        ports = [p for p in (self.run.get("port"), self.run.get("app_port")) if p]
        mine = set(self.kit_processes())
        for port in ports:
            want = ["cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
            ours, orphans = [], []
            for p in Path("/proc").iterdir():
                if not p.name.isdigit():
                    continue
                try:
                    args = [a.decode() for a in (p / "cmdline").read_bytes().split(b"\0") if a]
                except (OSError, UnicodeDecodeError):
                    continue
                if not (args and os.path.basename(args[0]) == "cloudflared" and args[1:] == want[1:]):
                    continue
                pid, ppid = int(p.name), self.parent(int(p.name))
                age = self.proc_age(pid) or 0
                if ppid in mine:
                    ours.append((age, pid))
                elif ppid is not None and not self.is_kit(ppid):
                    orphans.append((age, pid))
            ours.sort()                                  # youngest first: the one the kit uses now
            for age, pid in ours[1:] + orphans:
                if age > 300:
                    try:
                        os.kill(pid, signal.SIGTERM)
                        self.alert("tunnel_tidy", "info", f"남은 cloudflared (port {port}, pid {pid}) 정리", push=False)
                    except OSError:
                        pass

    def daily_digest(self, status):
        now = kst_now()
        day = now.strftime("%Y-%m-%d")
        if now.hour < 9 or self.ws.get("digest_day") == day or not self.ws.get("market_open_seen"):
            return
        self.ws["digest_day"] = day
        a, l = status["agent"], status["llm"]
        st = S.read_json(self.sd / "status_state.json", {})
        yday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        y = (st.get("days") or {}).get(yday) or S.new_day()
        body = (f"크레딧 {S.fmt(a.get('credits'))} ({'학생 ' + str(a.get('rank')) + '/' + str(a.get('rank_of')) + '위' if a.get('rank') else '순위 -'})\n"
                f"어제 판매 {y['deals']}건 · 매출 {S.fmt(y['sales'])} · 손님 {len(y['customers'])}명 · 매입 {S.fmt(y['bought'])}\n"
                f"LLM 누적 ${l.get('spent_total_usd') or 0:.2f}"
                + (f" / ${l['total_cap_usd']:g}" if isinstance(l.get('total_cap_usd'), (int, float)) else "")
                + f" · 모델 {l.get('model') or '-'}")
        self.notify("digest:" + day, "info", "R4 아침 요약", body, repeat=20 * 3600)

    # --- publish

    # 11-26 owner: "이런 경고만 ntfy로" - the phone gets the light model's [경고] lines, plus the shop going dark
    # (kit_down: nobody would answer customers). Everything else stays in the app and the logs.
    PUSH_ONLY = ("agent_warning", "kit_down", "infodesk", "refund")       # 11-26 owner: "연락 오면 ntfy" (info desk contacts and sales)

    def notify(self, key, level, title, body, repeat=None):
        if not str(key).startswith(self.PUSH_ONLY):
            return "app-only"
        return N.send(title, body, PRIO[level], key=key, repeat=REPEAT[level] if repeat is None else repeat,
                      tags=[{"crit": "rotating_light", "warn": "warning", "info": "information_source"}[level]],
                      dry_run=self.dry)

    def publish(self):
        al = S.read_json(self.sd / "alerts.json", {})
        active, recent = al.setdefault("active", {}), al.setdefault("recent", [])
        now = int(time.time())
        label = "[리허설] " if self.run.get("mode") == "rehearsal" else ""
        for key, (level, text, push, repeat) in self.found.items():
            a = active.get(key)
            if a is None:
                a = active[key] = {"first": now}
                if level != "info" or push:
                    recent.insert(0, {"level": level, "text": text, "ts": now})
            a.update(level=level, text=text, last=now, gone=0)
            if push and (level != "info" or not a.get("told")):
                r = self.notify(f"{key}:{level}", level, f"{label}R4 {LEVEL_KO[level]}: {text.split(' → ')[0][:60]}", text,
                                repeat=repeat)
                a["told"] = a.get("told") or r in ("sent", "dry-run")
        for key in list(active):
            if key in self.found:
                continue
            a = active[key]
            a["gone"] = a.get("gone", 0) + 1
            if a["gone"] >= 2 or a.get("level") == "info":
                active.pop(key)
                if a.get("level") in ("crit", "warn"):
                    text = "해결됨: " + str(a.get("text", "")).split(" → ")[0]
                    recent.insert(0, {"level": "ok", "text": text, "ts": now})
                    if a.get("told"):
                        self.notify(f"ok:{key}:{a.get('first')}", "info", f"{label}R4 해결됨", text, repeat=86400)
        del recent[40:]
        S.write_json_atomic(self.sd / "alerts.json", al)

    def round_once(self):
        self.found = {}
        with S.state_lock(self.cfg):
            status, extra = S.collect(self.cfg)
            self.kit_age = 0
            for check in (lambda: self.check_kit(extra), lambda: self.check_endpoint(extra),
                          lambda: self.check_proxy(extra), lambda: self.check_market(extra, status),
                          lambda: self.check_credits(extra, status), self.check_logs, self.check_react,
                          self.check_tools, self.check_probe, self.check_orders, self.check_restock_canary, self.check_card, self.check_phrases, self.check_endgame, self.check_feel, self.check_board_log, self.check_forum_tick, self.check_findings, self.check_tasks, self.check_wallet, self.check_events, self.check_prices,
                          lambda: self.check_market_position(status),
                          lambda: self.check_wallet_disk(status),
                          self.archive_rotated_log,
                          self.tidy_tunnels):
                try:
                    check()
                except Exception as e:                   # one broken check must not stop the others
                    self.alert(f"watch_error:{getattr(check, '__name__', 'check')}", "info",
                               f"watch 점검 오류 {type(e).__name__}: {e}", push=False)
                    traceback.print_exc()
            self.publish()
            S.merge_alerts(self.cfg, status)
            S.save(self.cfg, status, extra)
            try:
                self.daily_digest(status)
            except Exception:
                traceback.print_exc()
        S.write_json_atomic(self.sd / "watch_state.json", self.ws)
        return status, extra


def window_bell(w):
    """A thread that tells the agent a restock window is about to open, 8 seconds ahead, once per window. The agent
    plans its own wake-ups, but a sleep that runs past the opening (it happened: a fractional sleep became 300 s) costs
    most of a 180 s window, and a window is the only time stock can be bought. A message wakes the agent at once."""
    import threading

    def run():
        told = told2 = 0
        while True:
            try:
                _, r, _ = S.fetch(f"{w.cfg['market']}/api/restock", timeout=10)
                now = time.time()
                if not isinstance(r, dict) or not r.get("opens_at"):
                    time.sleep(30)
                    continue
                opens = float(r["opens_at"])
                # 11-25 20:30: ring only when the agent missed the opening (no restock call from 60 s before opens_at
                # until 25 s after it): every bell costs the agent a turn and a reply, and on time it is not needed
                # 12-05 18:55: params.escalation.bell_ahead_s > 0 rings that many seconds BEFORE every opening (the
                # routine model is Haiku now and neither model keeps time: 18:43 Sonnet called restock 26 s early,
                # slept 300 s and missed the whole window, and the early call counted as "called", so no bell came;
                # 18:48 Haiku slept 1,500 s for a window 986 s away). A call counts only from 12 s before the opening;
                # one more ring 40 s into a window nobody answered.
                try:
                    ahead = float(((json.loads((w.dir / "ops" / "params.json").read_text(encoding="utf-8")) or {})
                                   .get("escalation") or {}).get("bell_ahead_s") or 0)
                except (OSError, ValueError, TypeError):
                    ahead = 0.0
                closes = float(r.get("closes_at") or opens + 180)
                start = opens - ahead if ahead > 0 else opens + 25
                late = ahead > 0 and opens != told2 and opens + 40 <= now <= closes - 60
                if (opens != told and start <= now <= closes - 60) or late:
                    if late:
                        told2 = opens
                    told = opens
                    called = False
                    try:                                  # agent-kit.log notes a move when it starts ("HH:MM:SS [mind] restock | ...", UTC)
                        day = time.strftime("%Y-%m-%d", time.gmtime(now))
                        for line in S.tail_text(w.dir / "logs" / "agent-kit.log", 40_000).splitlines()[-200:]:
                            if "[mind] restock" in line or "restock sent" in line:
                                t = time.mktime(time.strptime(day + " " + line[:8], "%Y-%m-%d %H:%M:%S")) - time.timezone
                                if opens - (12 if ahead > 0 else 60) <= t <= now + 5:
                                    called = True
                    except (OSError, ValueError):
                        pass
                    if not called and not w.dry and (w.sd / "hold").exists() is False:
                        w.tell_agent("[운영 감시] 재입고 창이 " + ("지금 열려 있습니다" if r.get("open") else "곧 열립니다")
                                     + f" (opens_at {int(opens)}, closes_at {int(r.get('closes_at') or 0)}). 아직 restock을 부르지 "
                                     "않았다면 지금 바로 부르세요. 이미 부른 뒤라면 이 메시지에는 답하지 않아도 됩니다.")
                    time.sleep(20 if ahead > 0 else 30)
                elif start - now > 0:
                    time.sleep(max(1, min(60, start - now)))
                elif ahead > 0 and opens != told2 and opens + 40 - now > 0:
                    time.sleep(max(1, min(30, opens + 40 - now)))
                else:
                    time.sleep(15)
            except Exception:
                time.sleep(30)
    threading.Thread(target=run, daemon=True, name="window-bell").start()


def task_bell(w):
    """A thread that hands the agent the owner's next tool task right after a restock window closes (12-01 19:55).
    With the heavy model off (params.escalation.heavy_off) the agent does tool work itself, but a reminder that came a few
    minutes before a window was answered "the window first" and then lost: after the window the agent went back to
    pulse / restock / sleep (#443 sat 3 h, #444 was acknowledged twice and never started). Right after a close there
    are 12-22 minutes until the next opening, the longest free stretch there is. One task at a time (ops/tasks.py
    next_tool_task), told again after every window until its check passes."""
    import threading

    def run():
        told = 0.0
        while True:
            try:
                _, r, _ = S.fetch(f"{w.cfg['market']}/api/restock", timeout=10)
                now = time.time()
                if not isinstance(r, dict) or not r.get("opens_at"):
                    time.sleep(30)
                    continue
                opens, closes = float(r["opens_at"]), float(r.get("closes_at") or 0)
                if now < opens:                           # closed: wait for the opening
                    time.sleep(max(5, min(60, opens - now + 2)))
                    continue
                time.sleep(max(1, closes - time.time() + 25))   # open: wait until the agent's restock call has returned
                if closes == told or w.dry or (w.sd / "hold").exists():
                    continue
                told = closes
                params = S.read_json(Path(__file__).resolve().parent / "params.json", {}) or {}
                if not (params.get("escalation") or {}).get("heavy_off"):
                    continue                              # with the heavy model on, the work slot hands tool tasks out
                import tasks
                t = tasks.next_tool_task(w.cfg)
                if not t:
                    continue
                _, r2, _ = S.fetch(f"{w.cfg['market']}/api/restock", timeout=10)
                left = int((float((r2 or {}).get("opens_at") or 0) - time.time()) / 60) if isinstance(r2, dict) else 0
                nxt = float((r2 or {}).get("opens_at") or 0) if isinstance(r2, dict) else 0
                # 12-02 11:00: one tell gives one run of about 20 steps (35 s): for #449 the agent read 16 code slices, wrote
                # a note ("Run is ending") and slept 10 min until the next window. While the gap lasts, each time it goes
                # to sleep with the task still open it is told to go on from its note (at most BELL_MORE times a gap).
                # 12-02 12:20 (owner "1, 2 적용해줘"): a task whose check passes with 5+ minutes of the gap left is followed
                # by the next one at once (it waited for the next window, 20 minutes, with eight short tasks queued).
                seen = set()
                while t and t["id"] not in seen and time.time() < nxt - 300:
                    seen.add(t["id"])
                    left = int((nxt - time.time()) / 60)
                    w.tell_agent(tasks.task_message(t, again=bool(t.get("tells")), lead=tasks.BELL_LEAD.format(left=max(left, 0))))
                    tasks.mark_told(w.cfg, t["id"])
                    more, since = 0, time.time()
                    is_open = lambda: any(x["id"] == t["id"] and x["status"] == "open" for x in tasks.load(w.cfg))
                    while time.time() < nxt - 240:
                        time.sleep(15)
                        if not is_open():
                            break
                        if more >= tasks.BELL_MORE:
                            continue                      # no more reminders in this gap; still wait for its check to pass
                        try:
                            with open(w.dir / "logs" / "react.jsonl", "rb") as fh:
                                fh.seek(0, 2)
                                fh.seek(max(0, fh.tell() - 200000))
                                last = json.loads(fh.read().decode("utf-8", "replace").strip().splitlines()[-1])
                        except Exception:
                            continue
                        if last.get("action") == "sleep" and float(last.get("ts") or 0) > since:
                            left = int((nxt - time.time()) / 60)
                            w.tell_agent(f"[사장 과제 #{t['id']} 이어서] 다음 입고 창까지 약 {left}분 남았습니다. 잠들지 말고(sleep 하지 말고) 방금 노트에 "
                                         "적은 곳부터 이어서 고치고 시험하세요. 읽기는 충분하면 멈추고 고치기로 넘어갑니다. 창 1분 전에만 멈춥니다.")
                            more, since = more + 1, time.time()
                    if is_open():
                        break                             # not finished: nothing else is started in this gap
                    t = tasks.next_tool_task(w.cfg)
            except Exception:
                time.sleep(30)
    threading.Thread(target=run, daemon=True, name="task-bell").start()


def forum_bell(w):
    """11-27 (owner: "5분에 한번씩 올라가는거 맞지?"): the sign goes out when a message reaches our handler 5 min after
    the last post; with the round every 60 s it came 5.5-5.6 min apart. This thread looks every 10 s and sends the
    handler one short probe as soon as forum_minutes have passed (the probe makes its forum tick post)."""
    import threading

    def run():
        nudged = 0.0
        while True:
            try:
                time.sleep(10)
                port = w.run.get("port")
                if not port or w.dry or (w.sd / "hold").exists():
                    continue
                every = float((S.read_json(Path(__file__).resolve().parent / "params.json", {}) or {}).get("forum_minutes", 5)) * 60
                last = float((S.read_json(w.dir / "state" / "forum_last.json", {}) or {}).get("t") or 0)
                now = time.time()
                if now - last >= every + probe_cfg()["forum_grace_s"] and now - nudged >= 25:
                    nudged = now
                    probe_shop(port, "안녕하세요")
            except Exception:  # noqa: BLE001
                time.sleep(30)
    threading.Thread(target=run, daemon=True, name="forum-bell").start()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["loop", "once"])
    ap.add_argument("--dir")
    ap.add_argument("--state-dir", help="default ~/.local/state/r4-ops/<folder>-<hash> (what run.sh uses)")
    ap.add_argument("--market")
    ap.add_argument("--name")
    ap.add_argument("--proxy")
    ap.add_argument("--interval", type=int, default=60)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="print alerts instead of pushing them")
    g.add_argument("--push", action="store_true", help="push even in a rehearsal")
    a = ap.parse_args()
    cfg = S.config(a)
    run = S.read_json(cfg["state_dir"] / "run.json", {})
    dry = a.dry_run or (run.get("mode") == "rehearsal" and not a.push)
    if run.get("mode") == "rehearsal" and not os.environ.get("R4_NOTIFY_STATE"):
        N.STATE = cfg["state_dir"] / "notify.json"      # never the live dedupe keys and push budget (run.sh does the same)
    w = Watch(cfg, dry)
    if a.cmd == "loop":
        window_bell(w)
        forum_bell(w)
        task_bell(w)
    while True:
        t0 = time.time()
        try:
            w.run = S.read_json(cfg["state_dir"] / "run.json", {})
            status, extra = w.round_once()
            ag = status["agent"]
            act = [f"{v[0]}:{k}" for k, v in w.found.items() if v[0] != "info"]
            print(f"{S.now_kst():%m-%d %H:%M:%S} credits {S.fmt(ag.get('credits'))} rank {ag.get('rank')}/{ag.get('rank_of')} "
                  f"today {ag.get('deals_today')}건 llm ${status['llm'].get('spent_today_usd') or 0} "
                  f"alerts {', '.join(act) or 'none'}", flush=True)
            if a.cmd == "once":
                print(S.summary(status, extra))
                return
        except Exception:
            traceback.print_exc()
            if a.cmd == "once":
                return 1
        time.sleep(max(5, a.interval - (time.time() - t0)))


if __name__ == "__main__":
    sys.exit(main())
