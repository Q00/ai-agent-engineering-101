"""Read only known structured fields from the shop's existing ReAct trace. No model or network."""

import hashlib
import json
import os
import re
import time


ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
MAX_LINE = 256 * 1024
READ_BUDGET = 6 * 1024 * 1024


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


DEC = json.JSONDecoder(object_pairs_hook=unique)


def uid(obj):
    v = obj.get("unit") if isinstance(obj, dict) else None
    return hashlib.sha256(v.encode("ascii")).hexdigest() if isinstance(v, str) and ID.fullmatch(v) else None


def natural(v):
    return type(v) is int and 0 <= v <= 2**53-1


def array_prefix(text, route):
    """Walk JSON grammar from its root. Only completed elements on the exact array path count.

    The kit truncates observation at 2000 characters. Do not evaluate, repair JSON,
    or search arbitrary strings for plausible units or costs.
    """
    i = 0
    items = []
    def ws():
        nonlocal i
        while i < len(text) and text[i] in " \t\r\n":
            i += 1
    def char():
        ws()
        if i == len(text):
            raise EOFError
        return text[i]
    def raw():
        nonlocal i
        char()
        result, i = DEC.raw_decode(text, i)
        return result
    def walk(path):
        nonlocal i
        c = char()
        if c == "{" and path != route:
            i += 1
            seen = set()
            if char() == "}":
                i += 1
                return
            while True:
                k = raw()
                if type(k) is not str or k in seen:
                    raise ValueError("invalid object key")
                seen.add(k)
                if char() != ":":
                    raise ValueError("missing colon")
                i += 1
                nxt = path + (k,)
                if route[:len(nxt)] == nxt:
                    walk(nxt)
                else:
                    raw()
                sep = char()
                i += 1
                if sep == "}":
                    return
                if sep != ",":
                    raise ValueError("invalid object separator")
        elif c == "[" and path == route:
            i += 1
            if char() == "]":
                i += 1
                return
            while True:
                start = i
                try:
                    item = raw()
                except json.JSONDecodeError:
                    # Text is known to be a clipped kit observation; keep only the
                    # preceding fully delimited items, never this incomplete item.
                    if start < len(text):
                        raise EOFError from None
                    raise
                if isinstance(item, dict):
                    items.append(item)
                sep = char()
                i += 1
                if sep == "]":
                    return
                if sep != ",":
                    raise ValueError("invalid array separator")
        else:
            raw()
    try:
        walk(())
    except EOFError:
        pass
    except json.JSONDecodeError:
        # A non-target field after the array may also be clipped.
        pass
    return items


def fields(obj, route):
    node = obj
    for k in route:
        node = node.get(k) if isinstance(node, dict) else None
    return node


def extract(line):
    """Return only (unit-hash, exact cost) and (ts, fixed event, unit-hash|None, price|None)."""
    entry = DEC.decode(line)
    action = entry.get("action")
    ts = entry.get("ts")
    if action not in ("supply_stock","shop_inventory","sales_handler","reply") or not natural(ts):
        return [], [], False
    text = entry.get("observation")
    if not isinstance(text, str) or not text:
        return [], [], False
    if action == "reply":
        obj = fields(entry, ("args","data"))
        if not isinstance(obj, dict):
            return [], [], False
        rows = obj.get("checkouts") if isinstance(obj.get("checkouts"), list) else [obj]
        state = ("sent" if re.match(r"^\s*sent\b", text, re.I) else "transport_error"
                 if re.match(r"^\s*error\s*:", text, re.I) else None)
        # Only the presence of the field is checked. Its contents are never decoded, hashed or written.
        return [], [(ts,state,uid(x),x.get("price") if natural(x.get("price")) else None)
                    for x in rows if state and isinstance(x, dict) and "checkout_jwt" in x], False
    is_clipped = False
    route = {"supply_stock":("result","confirm","units"), "shop_inventory":("result","units"),
             "sales_handler":("result","data","checkouts")}[action]
    try:
        obj = DEC.decode(text)
        if not isinstance(obj, dict) or obj.get("ok") is not True:
            return [], [], False
        rows = fields(obj, route)
        if action == "sales_handler" and not isinstance(rows, list):
            rows = [fields(obj, ("result","data"))]
    except json.JSONDecodeError:
        # The successful wrapper starts with the kit's actual ok field, not nested buyer text.
        if len(text) != 2000 or not re.match(r'^\s*\{\s*"ok"\s*:\s*true\s*,', text):
            return [], [], True
        is_clipped = True
        rows = array_prefix(text, route)
    costs, events = [], []
    if isinstance(rows, list):
        for part in rows:
            if not isinstance(part, dict):
                continue
            digest = uid(part)
            if action == "sales_handler":
                if "checkout_jwt" in part and natural(part.get("price")):
                    events.append((ts, "issued", digest, part["price"]))
            elif digest and natural(part.get("cost")):
                costs.append((digest, part["cost"]))
    return costs, events, is_clipped


def ensure(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS mgr_cost(unit TEXT PRIMARY KEY,cost INTEGER,conflict INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS mgr_delivery(file INTEGER,position INTEGER,ord INTEGER,ts INTEGER,state TEXT,unit TEXT,price INTEGER,
                                               PRIMARY KEY(file,position,ord));
        CREATE TABLE IF NOT EXISTS mgr_cursor(id INTEGER PRIMARY KEY,ino INTEGER,position INTEGER,bad INTEGER,clipped INTEGER);
    """)


def scan(db, path, now=None):
    clock = int(time.time()) if now is None else now
    ensure(db)
    with open(path, "rb") as f:
        stat = os.fstat(f.fileno())
        inode = int(hashlib.sha256(f"{stat.st_dev}:{stat.st_ino}".encode()).hexdigest()[:15],16)
        prev = db.execute("SELECT ino,position,bad,clipped FROM mgr_cursor WHERE id=1").fetchone()
        pos, bad, clipped = prev[1:] if prev and prev[0]==inode and prev[1]<=stat.st_size else (0,0,0)
        f.seek(pos); start = pos
        with db:
            while f.tell()-start < READ_BUDGET:
                pos = f.tell()
                line = f.readline(MAX_LINE)
                if not line:
                    break
                if not line.endswith(b"\n"):
                    if len(line)<MAX_LINE:
                        break  # retry the incomplete last line on the next cycle
                    # Skip an oversized record, never persist or print its contents.
                    while line and not line.endswith(b"\n"):
                        line = f.readline(MAX_LINE)
                    bad += 1
                    pos = f.tell()
                    continue
                try:
                    costs, events, partial = extract(line.decode("utf8"))
                    clipped += int(partial)
                except (ValueError, TypeError, AttributeError, RecursionError):
                    bad += 1
                    pos = f.tell()
                    continue
                for unit, value in costs:
                    db.execute("""INSERT INTO mgr_cost VALUES(?,?,0) ON CONFLICT(unit) DO UPDATE SET
                               conflict=max(mgr_cost.conflict, mgr_cost.cost!=excluded.cost)""", (unit, value))
                for seq, event in enumerate(events):
                    db.execute("INSERT OR IGNORE INTO mgr_delivery VALUES(?,?,?,?,?,?,?)", (inode,pos,seq,*event))
                pos = f.tell()
            db.execute("INSERT OR REPLACE INTO mgr_cursor VALUES(1,?,?,?,?)", (inode,pos,bad,clipped))
            db.execute("DELETE FROM mgr_delivery WHERE ts<?", (clock-7*86400,))
    # `complete` is a cursor indicator, not a claim that every chat/fast-path action was logged.
    return {"complete": pos>=stat.st_size and not (bad or clipped), "bad":bad, "clipped":clipped,
            "caught_up":pos>=stat.st_size}


def costs(db):
    return {u: v if not c else None for u,v,c in db.execute("SELECT unit,cost,conflict FROM mgr_cost")}


def delivery(db, now):
    return db.execute("SELECT ts,state,unit,price FROM mgr_delivery WHERE ts>=? AND ts<=? ORDER BY ts,file,position,ord",
                      (now-86400, now)).fetchall()
