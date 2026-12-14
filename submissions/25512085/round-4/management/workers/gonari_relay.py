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
            if first_idle and key not in RUNS:
                candidates = sorted((x for x in feed["items"] if now - SEEN.get(x["id"], 0)
                                     >= (21600 if x["review"] else 1800)), key=lambda x: SEEN.get(x["id"], 0))
                RUNS[key] = (now, {x["id"] for x in candidates[:4]})
            allowed = RUNS.get(key, (0, set()))[1]
            rows = [x for x in feed["items"] if x["id"] in allowed
                    and (first_idle or not x["review"])]
        if not rows:
            return "", []
        lines = ["[고나리 진단 · 유휴 턴 참고] 고객과 기존 정책이 우선입니다. 직접 수정 여부는 매니저가 판단합니다.",
                 "승인 전용은 관찰만 하세요. 직접 제작·권한 변경·우회 도구 작성 금지.",
                 "자율 검토 항목을 실제 개선할 때만 forge_tool의 args.diagnosis_id에 해당 GON ID를 넣고 같은 도구명과 회귀 검사를 사용하세요."]
        for x in rows:
            route = "승인 전용" if x["review"] else "자율 검토"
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
        events = []
        for x in rows:
            e = {k: x[k] for k in ("id", "tool", "version", "review")}
            e["ts"] = now
            if (not x["review"] and action["action"] == "forge_tool" and isinstance(args, dict)
                    and args.get("diagnosis_id") == x["id"] and args.get("name") == x["tool"]
                    and not {"approved_request", "approved_request_id", "approval_digest"}.intersection(args)
                    and isinstance(args.get("logic"), str) and isinstance(args.get("test"), str)):
                e["request_id"] = request_id(args)
            events.append(e)
        with LOCK:
            EVENTS.parent.mkdir(parents=True, exist_ok=True)
            with EVENTS.open("a", encoding="ascii") as f:
                f.write("".join(json.dumps(e) + "\n" for e in events))
            for e in events:
                SEEN[e["id"]] = now
    except Exception:
        # Advisory bookkeeping must never fail an ongoing sale.
        return
