"""Idle Shop model adapter. Never dispatch actions, edit replies or store prompt bodies."""
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import struct
import threading
import time

from gonari_policy import REASONS, decision, interval

FEED = Path(r"C:\ProgramData\AquariumMarketApproval\tool-forge\gonari-signals\current.json")
EVENTS = Path.home() / "AppData/Local/AquariumMarket/gonari-receipts.jsonl"
PREFIX = "You are 온종일마트, one agent with these market roles: "
LOCK = threading.Lock()
SEEN = {}
RUNS = {}


def shop_peer(handler, shop):
    """Check the live loopback caller. The kit delegates HTTP to its own child."""
    import ctypes as c
    from ctypes import wintypes as w
    if handler.client_address[0] != "127.0.0.1" or not handler.headers.get("User-Agent", "").startswith("agent-market-kit/"):
        return False
    size = w.DWORD()
    get_tcp = c.windll.iphlpapi.GetExtendedTcpTable
    for _ in range(3):
        buf = c.create_string_buffer(size.value) if size.value else None
        rc = get_tcp(buf, c.byref(size), False, socket.AF_INET, 5, 0)
        if rc == 122:
            continue
        if rc or not buf:
            return False
        n, = struct.unpack_from("<I", buf)
        rows = list(struct.iter_unpack("<6I", buf.raw[4:4+24*n]))
        loop = int.from_bytes(socket.inet_aton("127.0.0.1"), "little")
        if {pid for s,a,p,_,_,pid in rows if s == 2 and a == loop and socket.ntohs(p) == 8800} != {shop}:
            return False
        callers = [pid for s,a,p,b,q,pid in rows if s == 5 and a == b == loop
                   and socket.ntohs(p) == handler.client_address[1] and socket.ntohs(q) == handler.server.server_port]
        if len(callers) != 1:
            return False
        if callers[0] == shop:
            return True

        class Entry(c.Structure):
            _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", c.c_size_t),
                        ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD),
                        ("priority", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]
        kernel = c.WinDLL("kernel32")
        kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
        handle = kernel.CreateToolhelp32Snapshot(2, 0)
        if not handle or handle == w.HANDLE(-1).value:
            return False
        try:
            row = Entry()
            row.size = c.sizeof(row)
            ok = kernel.Process32FirstW(w.HANDLE(handle), c.byref(row))
            while ok:
                if row.pid == callers[0]:
                    return row.parent == shop and row.exe.lower() == "python.exe"
                ok = kernel.Process32NextW(w.HANDLE(handle), c.byref(row))
        finally:
            kernel.CloseHandle(w.HANDLE(handle))
        return False
    return False


def eligible(messages, wallet):
    if len(messages) < 2 or messages[0].get("role") != "system" or messages[1].get("role") != "user":
        return False
    system, ctx = messages[0]["content"], messages[1]["content"]
    if (not system.startswith("You are an autonomous agent in a live market")
            or "A2A customers are waiting" in system or not ctx.startswith(PREFIX)
            or "\n\nYour Agent Card is " not in ctx
            or any("Messages waiting for you" in m["content"] or "New messages waiting" in m["content"]
                   or "Submit the approved tool package" in m["content"] for m in messages)):
        return False
    roles = json.loads(ctx[len(PREFIX):].split(". Your Agent Card: ", 1)[0])
    return set(roles) == {"shop"} and roles["shop"]["wallet"].lower() == wallet


def offer(handler, messages, wallet):
    """Only attach to new idle runs, keeping the same IDs for read_tool follow-ups."""
    try:
        if not eligible(messages, wallet):
            return "", []
        now = int(time.time())
        feed = json.loads(FEED.read_bytes())
        if not 0 <= now - feed["ts"] <= 180 or not feed["items"] or not shop_peer(handler, feed["pid"]):
            return "", []
        # On return from a customer the kit discards the customer thread and
        # appends a fresh ordinary context to the initial one. It can have
        # three messages before the first idle action, even without an offer.
        first_idle = len(messages) == 2 or (
            messages[-1].get("role") == "user"
            and messages[-1]["content"].startswith(PREFIX)
            and eligible([messages[0], messages[-1]], wallet))
        key = hashlib.sha256(messages[1]["content"].encode()).digest()
        with LOCK:
            for stale in [k for k,v in RUNS.items() if now - v[0] > 600]:
                del RUNS[stale]
            current = [x for x in feed["items"] if x.get("expires", now) >= now]
            if first_idle:
                def due(x):
                    seen = SEEN.get(x["id"], 0)
                    return x.get("next_at", 0) <= now and (
                        seen < x.get("epoch", 0) or now - seen >= interval(x))
                rows = sorted(filter(due, current), key=lambda x: (
                    not bool(x.get("epoch") and not x.get("delivered")), bool(x.get("quiet")),
                    x.get("kind") != "carrying", x["review"], x.get("delivered") or 0))[:4]
                RUNS[key] = (now, {x["id"] for x in rows})
            else:
                allowed = RUNS.get(key, (0, set()))[1]
                rows = [x for x in current if x["id"] in allowed and not x["review"] and not x.get("quiet")]
        if not rows:
            return "", []
        lines = ["[고나리 · 유휴 턴] 고객과 기존 정책 우선. 스스로 판단하세요. 판단 기록 자체는 실행·승인이 아닙니다.",
                 '기존 단일 JSON 응답에 action, args와 같은 최상위 필드로 "gonari_decisions":[{"id":"해당 ID","choice":"선택 코드","reason":"근거 코드"}]를 추가하세요. 각 ID당 하나씩, args에 넣지 마세요.',
                 "근거 코드 " + "/".join(sorted(REASONS))]
        if any(x.get("kind") == "carrying" for x in rows):
            lines.append("STK 재고는 hold/observe/promote/price_review 중 선택. 가격 검토는 승인 전 변경 금지. 홍보는 기존 허용 경로와 게시 간격 준수, 중복 금지. 최신 재고 재확인.")
        if any(x.get("kind") != "carrying" for x in rows):
            lines.extend(["GON 진단은 observe/unnecessary/request_approval 중 선택. 승인 전용은 직접 제작·권한 변경·우회 금지.",
                          "자율 검토만 improve도 가능. 실제 개선 시 forge_tool의 args.diagnosis_id에 해당 GON ID를 넣고 같은 도구명과 회귀 검사를 사용하세요."])
        for x in rows:
            if x.get("kind") == "carrying":
                lines.append(f"{x['id']} · {x['sku']} C등급 {x['qty']}개 · 개당 {x['price']}cr · 총 보관료 {x['hourly']}cr/h, {x['wait']}시간 대기 {x['cost']}cr · 판매 {x['sold']} 견적 {x['quotes']} 시장거래 {x['trades']}")
                continue
            route = "승인 전용" if x["review"] else "자율 검토"
            if x.get("quiet"):
                route += f" · 오류 후 최근 정상 {x['clean']}회"
            elif x.get("epoch"):
                route += " · 오류 재발"
            lines.append(f"{x['id']} · {x['tool']} v{x['version']} · {route} · {x['reason']} · {x['evidence']} · {x['goal']}")
        return "\n\n" + "\n".join(lines), rows
    except Exception:
        return "", []


def move(text):
    at = text.find("{")
    while at >= 0:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text, at)
            if isinstance(obj, dict) and isinstance(obj.get("action"), str):
                return obj
        except ValueError:
            pass
        at = text.find("{", at + 1)
    return {}


def request_id(args):
    """Mirror the kit's content address without writing a draft. Tested against submit_request."""
    payload = dict(schema=1, name=args["name"], logic=args["logic"], test=args["test"],
                   description=str(args.get("description", ""))[:600], permission=args.get("permission", {}))
    fixture = args.get("fixture_id")
    if isinstance(fixture, str) and re.fullmatch("[a-z_]{1,48}", fixture):
        payload["fixture_id"] = fixture
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(blob).hexdigest()[:32]


def record(rows, text):
    """Record delivery only after the HTTP response completed. A claim is not execution."""
    if not rows:
        return
    try:
        action = move(text)
        if not action:
            return
        now = int(time.time())
        args = action.get("args") or {}
        choices = action.get("gonari_decisions")
        if not isinstance(choices, list) or len(choices) > 4:
            choices = []
        events = []
        for x in rows:
            e = {k: x[k] for k in ("id", "tool", "version", "review")}
            e["ts"] = now
            e["protocol"] = 2
            picks = [v for v in choices if isinstance(v, dict) and v.get("id") == x["id"]]
            if len(picks) == 1 and x.get("expires", now) >= now:
                e.update(decision(x, picks[0]) or {})
            if (not x["review"] and action["action"] == "forge_tool" and isinstance(args, dict)
                    and args.get("diagnosis_id") == x["id"] and args.get("name") == x["tool"]
                    and not {"approved_request", "approved_request_id", "approval_digest"}.intersection(args)
                    and isinstance(args.get("logic"), str) and isinstance(args.get("test"), str)):
                e["request_id"] = request_id(args)
            events.append(e)
        with LOCK:
            events = [e for e in events if "request_id" in e or "choice" in e or
                      now - SEEN.get(e["id"], 0) >= 30]
            if not events:
                return
            EVENTS.parent.mkdir(parents=True, exist_ok=True)
            with EVENTS.open("a", encoding="ascii") as f:
                f.write("".join(json.dumps(e) + "\n" for e in events))
            for e in events:
                SEEN[e["id"]] = now
    except Exception:
        # Advisory bookkeeping must never fail an ongoing sale.
        return
