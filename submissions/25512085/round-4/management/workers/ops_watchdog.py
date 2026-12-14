import json
import hashlib
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

ANCHOR = pathlib.Path(r"C:\ProgramData\AquariumMarketApproval")
PROJ = ANCHOR / "project"
SLOT = ANCHOR / "promo-forum-private"
TALK_LOG = PROJ / "logs" / "talk.jsonl"
RULES_FILE = PROJ / "sales_handler_rules.json"
HIST_FILE = PROJ / "app" / "staff-chat" / "history.json"
STATE_FILE = PROJ / "app" / "staff-chat" / "ops_watchdog_state.json"
LOG_FILE = PROJ / "logs" / "ops-watchdog.log"
KEY_FILE = ANCHOR / "home" / "gemini.key"
KIT_LOG = PROJ / "logs" / "agent-kit.log"
KIT_STATE = PROJ / "market_input" / "ops_shop_kit_watch.json"
CUSTOMER_REQUESTS = PROJ / "data" / "customer_requests.jsonl"

INTERVAL = 120  # 2 minutes
HISTORY_LOCK = threading.Lock()

COMPLAINT_RE = re.compile(
    r"(보류|구매하지|안\s*됐|안됐|억지로|환불|다른\s*상품|잘못|틀렸|아닌데|취소|거절|미지급)",
    re.IGNORECASE,
)
SUSPECT_UNSTOCKED_RE = re.compile(
    r"(우유|세제|화장지|휴지|치약|칫솔|샴푸|라면|생수|밥솥|돼지고기|소고기|맥주|소주|막걸리|된장|고추장)",
    re.IGNORECASE,
)


def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"{ts} [ops-watchdog] {msg}\n"
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def read_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json_atomic(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def get_market_json(path):
    req = urllib.request.Request("https://market.ourolabs.ai" + path, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))



def _unwrap_local_reply(raw):
    s = (raw or "").strip()
    if s.startswith("{") and s.endswith("}"):
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                for k in ("message", "reply", "text", "content", "answer"):
                    if isinstance(obj.get(k), str) and obj[k].strip():
                        return obj[k].strip()
                if isinstance(obj.get("args"), dict) and isinstance(obj["args"].get("text"), str):
                    return obj["args"]["text"].strip()
        except Exception:
            pass
    return s

def ask_gemini(system_prompt, user_prompt):
    body = json.dumps({
        "model": "gpt-5.6-terra",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 1200,
    }).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:9000/v1/chat/completions",
        data=body,
        headers={"Authorization": "Bearer local", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        j = json.loads(r.read().decode("utf-8"))
    return _unwrap_local_reply(j["choices"][0]["message"].get("content") or "")


def post_staff_chat(room, who, role, text):
    with HISTORY_LOCK:
        hist = read_json(HIST_FILE, {"ops": [], "promo": [], "meeting": []})
        if not isinstance(hist, dict):
            hist = {"ops": [], "promo": [], "meeting": []}
        lst = list(hist.get(room) or [])
        lst.append({"who": who, "role": role, "text": text, "ts": int(time.time())})
        hist[room] = lst[-80:]
        write_json_atomic(HIST_FILE, hist)


KST = timezone(timedelta(hours=9))
KIT_TIMEOUT, KIT_POLL = 180, 15
STAMP = re.compile(r"^(\d{2}:\d{2}:\d{2}) ")
BOOT = re.compile(r"^(\d{2}:\d{2}:\d{2}) \[kit\] agent_kit v[\d.]")
LOADED = re.compile(r"^\[forge\] loaded (\d+) tools:\s*(.*)$")
NOT_LOADED = re.compile(r"^\[forge\] ([a-zA-Z0-9_-]+): not loaded\b")
TOOL_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
HOST = re.compile(r"[a-z0-9-]{1,63}\.trycloudflare\.com")
PUBLIC_BUYER = re.compile(r"[가-힣A-Za-z][가-힣A-Za-z0-9 _]{0,24}-[a-fA-F0-9]{4,12}")
PROBE_REPLY = re.compile(r"검증\s*용\s*(?:견적|결제서)|테스트\s*용\s*(?:견적|결제서)|모의\s*결제서|sales_handler_probe", re.I)


def tail_records(path, limit):
    with path.open("rb") as f:
        stat = os.fstat(f.fileno())
        offset = max(0, stat.st_size - limit)
        f.seek(offset)
        if offset:
            offset += len(f.readline(limit))
        for line in f.read(limit).splitlines(keepends=True):
            if line.endswith(b"\n"):
                yield f"{stat.st_ino}:{offset}", line.decode("utf-8", "replace").rstrip("\r\n")
            offset += len(line)


def log_epoch(hms, anchor):
    ref = datetime.fromtimestamp(anchor, KST)
    h, m, s = map(int, hms.split(":"))
    point = ref.replace(hour=h, minute=m, second=s, microsecond=0)
    return int((point - timedelta(days=1) if point.timestamp() > anchor + 10 else point).timestamp())


def kit_log(path, replay=None):
    lines = [line for line in tail_records(path, 768 * 1024)]
    boots = [i for i, (_, line) in enumerate(lines) if BOOT.match(line)]
    if replay is not None:
        i = next((i for i in reversed(boots) if lines[i][1].startswith(replay + " ")), None)
        if i is None:
            raise ValueError("replay boot not found")
    else:
        i = boots[-1] if boots else None
    if i is None:
        return None, [line for _, line in lines]
    pos, row = lines[i]
    hms = BOOT.match(row)[1]
    token = f"{pos}:{hms}"
    end = next((j for j in boots if j > i), len(lines))
    return {"marker": token, "at": log_epoch(hms, path.stat().st_mtime)}, [line for _, line in lines[i:end]]


def bounded(path, limit):
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversized input")
    return raw


def manifest_a2a(project, tool):
    """Read only the loaded tool's permission, using forge_tool's YAML subset."""
    folder = project / "tools" / tool
    raw = bounded(folder / "permission.yml", 32 * 1024)
    rec = json.loads(bounded(folder / "forge.json", 32 * 1024))
    if rec.get("sha256", {}).get("permission.yml") != hashlib.sha256(raw).hexdigest():
        raise ValueError("permission not attested")
    block = None
    handles = None
    for row in raw.decode("utf-8").splitlines():
        line = row.split(" #")[0].strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition(":")
        if not row.startswith((" ", "\t")):
            block = key if not value.strip() else None
        elif block == "permission" and key == "handles":
            value = value.strip()
            handles = [x.strip().strip("'\"") for x in value[1:-1].split(",")] if value.startswith("[") and value.endswith("]") else value.strip("'\"")
    return handles is not None and "a2a" in handles


def kit_evidence(lines, boot_at, permissions):
    loaded, bad, joined, malformed = None, set(), False, False
    for line in lines:
        stamp = STAMP.match(line)
        if not stamp or not boot_at <= log_epoch(stamp[1], boot_at + KIT_TIMEOUT) <= boot_at + KIT_TIMEOUT:
            continue
        message = line[stamp.end():]
        if miss := NOT_LOADED.match(message):
            bad.add(miss[1])
        if listing := LOADED.match(message):
            tools = [name.strip() for name in listing[2].split(",")]
            if len(set(tools)) == len(tools) == int(listing[1]) and all(TOOL_NAME.fullmatch(n) for n in tools):
                loaded = tools
                malformed = False
            else:
                loaded, malformed = None, True
        if message.startswith("[market] shop joined"):
            joined = True
    handlers, unknown = [], []
    for tool in loaded or []:
        try:
            if permissions(tool):
                handlers.append(tool)
        except (OSError, ValueError, AttributeError, TypeError, RecursionError):
            if not (PROJECT / "tools" / ".active" / f"{tool}.json").exists():
                unknown.append(tool)
    return {"loaded": loaded, "malformed": malformed, "missing": sorted(bad),
            "joined": joined, "handlers": handlers, "unknown": unknown}


def boot_message(boot_at, now, evidence, hostname, previous):
    hhmm = datetime.fromtimestamp(boot_at, KST).strftime("%H:%M")
    loaded = evidence["loaded"]
    bad = evidence["missing"]
    handlers, unverified = evidence["handlers"], evidence["unknown"]
    problems = []
    if "sales_handler" in bad or (loaded is not None and "sales_handler" not in loaded):
        problems.append("결제서 도구(sales_handler)가 로드되지 않았어요")
    other = [tool for tool in bad if tool != "sales_handler"]
    if other:
        problems.append("미로딩 도구: " + ", ".join(other[:5]))
    if any(n != "sales_handler" for n in handlers):
        problems.append("A2A 처리 도구 충돌: " + ", ".join(handlers[:5]))
    elif loaded is not None and not unverified and "sales_handler" in loaded and not handlers:
        problems.append("sales_handler의 A2A 처리 등록이 없어요")
    ready = loaded is not None and evidence["joined"] and not unverified and handlers == ["sales_handler"]
    if not problems and now < boot_at + KIT_TIMEOUT and (not ready or not hostname):
        return None
    if not evidence["joined"]:
        problems.append("장터 재참가 미확인")
    if loaded is None:
        problems.append("로드 도구 목록 형식 오류" if evidence["malformed"] else "로드 도구 목록 미확인")
    if unverified:
        problems.append("A2A 권한 확인 불가: " + ", ".join(unverified[:5]))
    url = (" · 새 주소 https://" + hostname) if hostname and hostname != previous else ""
    if problems:
        return f"🚨 {problems[0]} — 재시작({hhmm})" + (" · " + " · ".join(problems[1:]) if len(problems) > 1 else "") + url
    return f"🔄 판매 키트 재시작({hhmm}) · 결제서 도구 정상 · 장터 재참가" + url + ("" if hostname else " · 미니앱 주소 미확인")


def listener_pid():
    output = subprocess.run(["netstat.exe", "-ano", "-p", "tcp"], capture_output=True, timeout=5, check=True).stdout
    for line in output.splitlines():
        cols = line.split()
        if (len(cols) >= 5 and cols[0] == b"TCP" and cols[1].endswith(b":8800")
                and cols[2].endswith(b":0") and cols[-1].isdigit()):
            return int(cols[-1])
    return None


class NoKitRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def quick_hostname(pid):
    if not pid:
        return None
    # WMI filters the command line on the server; the script returns only loopback metric ports.
    query = f"Name='cloudflared.exe' AND ParentProcessId={int(pid)} AND (CommandLine LIKE '%127.0.0.1:8800%' OR CommandLine LIKE '%localhost:8800%')"
    script = (f'$q=Get-CimInstance Win32_Process -Filter "{query}"; foreach($p in $q){{'
              'Get-NetTCPConnection -OwningProcess $p.ProcessId -State Listen -ErrorAction SilentlyContinue | '
              "Where-Object LocalAddress -eq '127.0.0.1' | ForEach-Object LocalPort}")
    ports = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                           capture_output=True, timeout=10).stdout.splitlines()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoKitRedirect())
    for port in ports[:5]:
        if not port.strip().isdigit() or not 0 < int(port) < 65536:
            continue
        try:
            with opener.open(f"http://127.0.0.1:{int(port)}/quicktunnel", timeout=2) as r:
                data = json.loads(r.read(2049))
            host = data.get("hostname") if isinstance(data, dict) else None
            if isinstance(host, str) and HOST.fullmatch(host):
                return host
        except (OSError, ValueError, RecursionError):
            continue
    return None


def first_actual_reply(path, boot_at):
    try:
        for _, line in tail_records(path, 768 * 1024):
            try:
                row = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(row, dict):
                continue
            ts, sender, reply = row.get("ts"), row.get("from"), row.get("reply")
            if (type(ts) not in (int, float) or ts < boot_at or not isinstance(sender, str) or
                    sender.startswith("손님-") or not PUBLIC_BUYER.fullmatch(sender) or
                    not isinstance(reply, str) or not reply.strip()):
                continue
            by = row.get("by")
            mode = by if by in ("tool", "mind") else "미확인"
            probe = bool(PROBE_REPLY.search(reply))
            msg = None
            if probe:
                msg = f"🚨 재시작 후 첫 실제 손님 답변에 점검용 문구가 나왔어요 (by={mode})"
            return {"mode": mode, "probe": probe, "message": msg}
    except OSError:
        pass
    return None


def post_kit_alert(event_id, text, path=None):
    with HISTORY_LOCK:
        return append_kit_alert(event_id, text, path)


def append_kit_alert(event_id, text, path=None):
    path = path or HIST_FILE
    for _ in range(3):
        try:
            raw = bounded(path, 4 * 1024 * 1024)
        except FileNotFoundError:
            raw = None
        hist = json.loads(raw) if raw is not None else {}
        if not isinstance(hist, dict):
            raise ValueError("staff history invalid")
        changed = False
        for room in ("gonari",):
            rows = hist.get(room, [])
            if not isinstance(rows, list):
                raise ValueError("staff room invalid")
            if any(isinstance(row, dict) and row.get("watchdog_event_id") == event_id for row in rows):
                continue
            hist[room] = (rows + [{"who": "고나리 (시스템 감시)", "role": "gonari", "text": text,
                                  "ts": int(time.time()), "watchdog_event_id": event_id}])[-80:]
            changed = True
        if not changed:
            return False
        fd, temp = tempfile.mkstemp(prefix=".shop-watch-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(hist, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            current = bounded(path, 4 * 1024 * 1024) if path.exists() else None
            if current == raw:
                os.replace(temp, path)
                return True
        finally:
            pathlib.Path(temp).unlink(missing_ok=True)
    raise OSError("history changed during write")


def watch_kit(state, *, now, snapshot, pid, hostname_for, permissions, first_reply, post):
    marker, lines = snapshot
    previous_pid = state.get("pid")
    changed_pid = bool(pid and previous_pid and previous_pid != pid)
    boot = state.get("boot")
    if marker and marker["marker"] != state.get("marker"):
        state["marker"] = marker["marker"]
        if not (boot and boot.get("synthetic") and abs(marker["at"] - boot["at"]) <= 45):
            baseline = boot is None and not changed_pid and now - marker["at"] > KIT_TIMEOUT
            boot = {"id": marker["marker"], "at": marker["at"],
                    "pid": pid if changed_pid or baseline or not previous_pid else None,
                    "health": baseline, "reply": baseline, "address": baseline, "baseline": baseline}
        else:
            boot.update(at=marker["at"], synthetic=False)
    elif changed_pid:
        if boot and not boot.get("pid") and now - boot["at"] <= KIT_TIMEOUT:
            boot["pid"] = pid
        else:
            boot = {"id": f"pid:{pid}:{now}", "at": now, "pid": pid, "synthetic": True}
    if pid and not previous_pid and boot and not boot.get("pid"):
        boot["pid"] = pid
    if pid:
        state["pid"] = pid
    if not boot:
        return "no boot evidence"
    state["boot"] = boot
    kind = "baseline (historical alerts suppressed)" if boot.get("baseline") else "monitored"
    if boot.get("address") and "hostname" not in state:
        hostname = hostname_for(pid)
        if hostname:
            state["hostname"] = hostname
    if not boot.get("health") or not boot.get("address"):
        host = hostname_for(boot.get("pid")) if boot.get("pid") == pid else None
        if not boot.get("health"):
            result = kit_evidence(lines, boot["at"], permissions)
            msg = boot_message(boot["at"], now, result, host, state.get("hostname"))
            if msg:
                post(boot["id"] + ":health", msg)
                boot["health"] = True
                if host:
                    boot["address"] = True
                    state["hostname"] = host
                kind = "health notified"
            else:
                kind = "boot pending"
        elif host:
            if host != state.get("hostname"):
                post(boot["id"] + ":address", "🔗 판매 키트 새 미니앱 주소 https://" + host)
            boot["address"] = True
            state["hostname"] = host
    if not boot.get("reply") and (reply := first_reply(boot["at"])):
        if reply["message"]:
            post(boot["id"] + ":reply", reply["message"])
        boot["reply"] = True
        kind += f"; first_actual={reply['mode']}, probe={reply['probe']}"
    return kind


def kit_monitor():
    while True:
        try:
            state = read_json(KIT_STATE, {})
            before = json.dumps(state, sort_keys=True)
            status = watch_kit(state, now=int(time.time()), snapshot=kit_log(KIT_LOG), pid=listener_pid(),
                               hostname_for=quick_hostname, permissions=lambda n: manifest_a2a(PROJ, n),
                               first_reply=lambda stamp: first_actual_reply(TALK_LOG, stamp), post=post_kit_alert)
            if json.dumps(state, sort_keys=True) != before:
                write_json_atomic(KIT_STATE, state)
            if not getattr(kit_monitor, "previous", None) or status != kit_monitor.previous:
                log("shop kit watch: " + status)
            kit_monitor.previous = status
        except Exception as exc:
            log(f"shop kit watch error: {type(exc).__name__}")
        time.sleep(KIT_POLL)


def scan_procurement_requests(state):
    if not CUSTOMER_REQUESTS.is_file():
        return state
    seen = dict.fromkeys(state.get("reported_procurement_requests", [])[-512:])
    now = int(time.time())
    for _, raw in tail_records(CUSTOMER_REQUESTS, 256 * 1024):
        try:
            row = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if not isinstance(row, dict) or row.get("sku") != "G2d703bf8":
            continue
        ref, stamp, buyer = row.get("id"), row.get("ts"), row.get("buyer")
        if (not isinstance(ref, str) or not re.fullmatch(r"[a-f0-9]{32}", ref) or ref in seen or
                type(stamp) is not int or not 0 <= now - stamp <= 86400 or not isinstance(buyer, str) or
                buyer.startswith("손님-") or not PUBLIC_BUYER.fullmatch(buyer)):
            continue
        post_kit_alert("procurement:" + ref,
                       f"📦 표백제(과탄산소다 2kg) 사입 희망: {buyer} · 요청 기록만 저장, 사입·결제 없음")
        seen[ref] = None
        state["reported_procurement_requests"] = list(seen)[-512:]
        write_json_atomic(STATE_FILE, state)
    return state


def scan_talks(state):
    if not TALK_LOG.exists():
        return state
    last_ts = float(state.get("last_ts") or 0)
    lines = TALK_LOG.read_text(encoding="utf-8", errors="replace").splitlines()

    if last_ts == 0:
        max_ts = time.time()
        for ln in lines[-20:]:
            try:
                max_ts = max(max_ts, float(json.loads(ln).get("ts") or 0))
            except Exception:
                pass
        state["last_ts"] = max_ts
        write_json_atomic(STATE_FILE, state)
        return state

    new_entries = []
    max_ts = last_ts
    for ln in lines[-120:]:
        try:
            d = json.loads(ln)
        except Exception:
            continue
        ts = float(d.get("ts") or 0)
        if ts <= last_ts:
            continue
        max_ts = max(max_ts, ts)
        frm = str(d.get("from") or "")
        if "손님-검증" in frm or "손님-체험" in frm or "컴플레인" in frm or "냉장고검증" in frm:
            continue
        new_entries.append(d)

    if max_ts > last_ts:
        state["last_ts"] = max_ts
        write_json_atomic(STATE_FILE, state)

    if not new_entries:
        return state

    anomalies = []
    busy_entries = []
    for d in new_entries:
        q = str(d.get("text") or "")
        a = str(d.get("reply") or "")
        by = str(d.get("by") or "")
        if "잠시 바빠서" in a:
            busy_entries.append(d)
        # 1. High-priority: payment / signature rejection / refund claim from buyer
        if re.search(r"(서명이.*확인되지|서명과\s*맞지\s*않|결제가\s*거절|결제\s*실패|환불|미지급|0x[0-9a-fA-F]{10,})", q):
            anomalies.append(("🚨 결제/서명 실패 또는 환불 문의", d))
        # 2. High-priority: manager falsely refusing sale (null grade, cert error, refusing reissue)
        elif re.search(r"(원문\s*등급이\s*null|등급이\s*비어|재발급할\s*수\s*없|거래를\s*보류|결제하지\s*말아)", a):
            anomalies.append(("🚨 매니저 오판 판매 거부/결제 불가", d))
        # 3. Tool issuing checkout on complaint/decline
        elif by == "tool" and COMPLAINT_RE.search(q) and "결제서(checkout_jwt)를 바로 발급" in a:
            anomalies.append(("⚠️ 컴플레인 중 자동결제서 발급", d))
        # 4. True unstocked mismatch (ignore when buyer explicitly mentioned 두유 or 청소기!)
        elif by == "tool" and SUSPECT_UNSTOCKED_RE.search(q) and "결제서(checkout_jwt)를 바로 발급" in a:
            if ("두유" in a and "두유" not in q) or ("청소기" in a and "청소기" not in q):
                anomalies.append(("⚠️ 미보유 품목 오매칭", d))

    if len(busy_entries) >= 2:
        anomalies.append((f"연속 답장 미전달({len(busy_entries)}건)", busy_entries[-1]))

    if not anomalies:
        return state

    cur_rules = read_json(RULES_FILE, {})
    summary_lines = [
        f"- [{kind}] 손님={d.get('from')} | 처리={d.get('by')}\n  문의: {str(d.get('text') or '')[:140]}\n  답변: {str(d.get('reply') or '')[:140]}"
        for kind, d in anomalies[:6]
    ]
    sys_p = (
        "당신은 '온종일마트'의 운영/개발 자동 감시 담당입니다. "
        "최근 감지된 응대 이상 징후와 현재 sales_handler_rules.json을 보고 사장님께 간결하게 원인을 보고하세요. "
        "불용어(extra_stop_tokens)나 defer 제외어(extra_defer_words) 또는 SKU 키워드(extra_sku_keys) 추가가 필요하면 "
        "꼭 필요한 경우에만 답변 마지막에 ```json ... ``` 블록으로 최소 단어(1~3개)만 제시하세요. 정상 손님 일반 표현(알려주세요·조건·확인·소포장·서명·등급 등)은 절대 extra_defer_words에 넣지 마세요."
    )
    user_p = f"[감지된 이상 징후]\n" + "\n".join(summary_lines) + f"\n\n[현재 sales_handler_rules.json]\n{json.dumps(cur_rules, ensure_ascii=False)}"
    try:
        report = ask_gemini(sys_p, user_p)
    except Exception:
        report = None
    report = ("🚨 **[자동 감시 보고]**\n" + report) if report else ("🚨 **[자동 감시 보고]**\n" + "\n".join(summary_lines))
    post_staff_chat("gonari", "고나리 (시스템 감시)", "gonari", report)
    log("posted ops auto-report")
    return state




def reconcile_expired_supply_pending():
    import importlib.util
    folder = pathlib.Path(__file__).resolve().parents[1] / 'onj-release-1213'
    spec = importlib.util.spec_from_file_location("supply_guard", folder / "supply_guard.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    status = guard.maintain(PROJ, folder / "archive", apply=True)
    now = int(time.time())
    if status["rotated"]:
        log("verified supply journal rotation " + status["sha256"][:16])
    if status["pending"] and now - getattr(reconcile_expired_supply_pending, "last", 0) >= 1800:
        log("supply requires ledger reconciliation, pending=" + str(status["pending"]))
        reconcile_expired_supply_pending.last = now
    # No time-based 'confirmed' writes. Only a verified settlement resolves pending.


def main():
    log("ops_watchdog v2 started (talk monitor + procurement requests, interval=120s)")
    threading.Thread(target=kit_monitor, name="shop-kit-monitor", daemon=True).start()
    state = read_json(STATE_FILE, {})
    while True:
        try:
            state = scan_talks(state)
        except Exception as e:
            log(f"loop error: {e}")
        try:
            state = scan_procurement_requests(state)
        except Exception as e:
            log(f"procurement monitor error: {type(e).__name__}")
        try:
            reconcile_expired_supply_pending()
        except Exception as e:
            log(f"supply pending reconcile error: {type(e).__name__}")
        time.sleep(INTERVAL)


if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--kit-replay":
        marker, lines = kit_log(KIT_LOG, sys.argv[2])
        result = kit_evidence(lines, marker["at"], lambda n: manifest_a2a(PROJ, n))
        host = quick_hostname(listener_pid())
        previous = sys.argv[3] if len(sys.argv) == 4 and HOST.fullmatch(sys.argv[3]) else host
        print(f"tools={len(result['loaded'] or [])} joined={result['joined']} handlers={result['handlers']} unknown={result['unknown']}")
        print(boot_message(marker["at"], marker["at"] + KIT_TIMEOUT, result, host, previous))
        reply = first_actual_reply(TALK_LOG, marker["at"])
        print(f"first_actual={reply['mode']} probe={reply['probe']}" if reply else "first_actual=not observed")
        if reply and reply["message"]:
            print(reply["message"])
    else:
        main()
