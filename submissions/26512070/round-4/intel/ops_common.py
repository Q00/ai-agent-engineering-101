"""Shared helpers for the operator scripts (health, experiments, daily report). Read-only toward the agent's data;
they write only under agent/ops/, which the kit copy keeps read-only to the agent's tools."""
import json, os, re, time
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent
AGENT = RUN / "agent"
OPS = AGENT / "ops"
OPS.mkdir(exist_ok=True)
ROUTINE = {"archive_market", "archive_sealed", "forum_archive", "scan", "inventory_summary", "reservation_audit",
           "publish_book", "village_patterns", "regulars", "ledger_inspect", "tick", "discount_analysis", "tool_excerpt"}


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def tail_jsonl(p, n=400, max_bytes=4 << 20):
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            lines = f.read().splitlines()[-n:]
    except OSError:
        return []
    out = []
    for x in lines:
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def our_urls():
    """Every public address our shop joined the market at (the shop URL changes with each tunnel)."""
    urls = set()
    for p in RUN.glob("*.log"):
        try:
            for m in re.finditer(r"shop joined as \S+ at (https://\S+?),", p.read_text(encoding="utf-8", errors="replace")):
                urls.add(m.group(1).rstrip("/"))
        except OSError:
            pass
    return urls


def our_sales(since=0):
    """Our settles in the public ledger (sealed ones too: they still name the shop)."""
    urls, out = our_urls(), []
    try:
        f = open(AGENT / "data" / "ledger.jsonl", encoding="utf-8")
    except OSError:
        return out
    with f:
        for line in f:
            if '"settle"' not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            d = r.get("data") or {}
            if r.get("kind") == "settle" and r["ts"] >= since and str(d.get("shop", "")).rstrip("/") in urls:
                s = {"ts": r["ts"], "seq": r["seq"], "amount": d.get("amount"), "buyer": d.get("buyer"),
                     "name": d.get("name"), "sealed": bool(d.get("sealed"))}
                if s["sealed"]:                         # details of our own sealed sales, kept by archive_sealed
                    det = ((read_json(AGENT / "data" / "sealed" / f"seq-{r['seq']}.json", {}) or {})
                           .get("response") or {}).get("data") or {}
                    for k in ("amount", "buyer", "name"):
                        s[k] = s[k] or det.get(k)
                    s["name"] = s["name"] or det.get("item")
                out.append(s)
    return out


def talks(since=0):
    """Messages customers wrote to our shop (logs/talk.jsonl, kept by the kit)."""
    return [r for r in tail_jsonl(AGENT / "logs" / "talk.jsonl", 5000) if r.get("ts", 0) >= since]


def kit_alive():
    try:
        pid = int((RUN / "kit.pid").read_text().strip())
    except (OSError, ValueError):
        return False
    try:
        import subprocess
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=10).stdout
        return str(pid) in out
    except Exception:
        return False


def hm(ts):
    return time.strftime("%m-%d %H:%M", time.localtime(ts)) if ts else "-"
