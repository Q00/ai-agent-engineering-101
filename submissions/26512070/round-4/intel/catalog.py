"""Data catalog for 이야기장부 (meta-harness, operator side; read-only toward the agent's data).

Writes agent/data/CATALOG.md (short, shown to the agent every run by the kit copy) and agent/data/catalog.json
(full detail): for every data store, its size, freshness, shape (JSONL keys, JSON top keys, SQLite tables,
columns, row counts and indexes), the tool that writes it, the tools that read it, and how to read it cheaply.

    python -I -X utf8 catalog.py
"""
import json, os, re, sqlite3, time
from pathlib import Path

AGENT = Path(__file__).resolve().parent.parent / "agent"
BIG = 5 * 1024 * 1024
SKIP = {".tmp", ".lock"}


def tools_io():
    writers, sources = {}, {}
    for d in (AGENT / "tools").iterdir():
        if not d.is_dir() or d.name.startswith("."):
            continue
        perm = (d / "permission.yml").read_text(encoding="utf-8") if (d / "permission.yml").exists() else ""
        m = re.search(r"write:\s*\[([^\]]*)\]", perm)
        for w in (m.group(1).split(",") if m else []):
            w = w.strip().strip("'\"")
            if w:
                writers.setdefault(w.rstrip("/"), []).append(d.name)
        sources[d.name] = (d / "logic.py").read_text(encoding="utf-8", errors="replace") if (d / "logic.py").exists() else ""
    return writers, sources


def lines_and_last(p):
    n, last = 0, b""
    with open(p, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            n += b.count(b"\n")
        size = f.tell()
        f.seek(max(0, size - 65536))
        tail = f.read().splitlines()
        last = next((x for x in reversed(tail) if x.strip()), b"")
    try:
        keys = list(json.loads(last).keys())[:12]
    except Exception:
        keys = []
    return n, keys


def describe(p):
    st = p.stat()
    d = {"path": str(p.relative_to(AGENT)).replace("\\", "/"), "mb": round(st.st_size / 1048576, 1),
         "age_min": int((time.time() - st.st_mtime) / 60)}
    if p.suffix == ".jsonl":
        d["rows"], d["keys"] = lines_and_last(p)
    elif p.suffix == ".json":
        if st.st_size < 60 * 1048576:
            try:
                j = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(j, dict):
                    d["top"] = {k: (len(v) if isinstance(v, (list, dict)) else type(v).__name__) for k, v in list(j.items())[:10]}
                elif isinstance(j, list):
                    d["top"] = {"list": len(j)}
            except Exception as e:
                d["top"] = {"unreadable": type(e).__name__}
    elif p.suffix == ".db":
        c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        tabs = {}
        for (t, sql) in c.execute("select name, sql from sqlite_master where type='table' and name not like '%fts_%' and name not like 'sqlite_%'"):
            if "VIRTUAL" in (sql or "").upper():    # full-text tables: searched with MATCH, not indexed
                continue
            cols = [r[1] for r in c.execute(f"pragma table_info('{t}')")]
            try:
                rows = c.execute(f"select count(*) from '{t}'").fetchone()[0]
            except sqlite3.Error:
                rows = None
            idx = [r[1] for r in c.execute(f"pragma index_list('{t}')")]
            tabs[t] = {"rows": rows, "cols": cols[:14], "indexes": idx}
        d["tables"] = tabs
        c.close()
    return d


def hint(d):
    h = []
    if d["path"].endswith(".jsonl") and d["mb"] * 1048576 > BIG:
        h.append("big append log: read only new lines from a saved byte offset (cursor), never the whole file")
    if d["path"].endswith(".json") and d["mb"] * 1048576 > BIG:
        h.append("big JSON rewritten whole each time: move to SQLite with one row per item")
    for t, v in (d.get("tables") or {}).items():
        if (v["rows"] or 0) > 50000 and not v["indexes"]:
            h.append(f"{t}: {v['rows']} rows with no index: add indexes on the columns you filter by (ts, author, sku)")
    return h


def main():
    writers, sources = tools_io()
    items = []
    for p in sorted(list((AGENT / "data").rglob("*")) + list((AGENT / "app").glob("*.json")) + [AGENT / "memory.md", AGENT / "card.json"]):
        if not p.is_file() or p.suffix in SKIP or "test_" in p.name or p.name.startswith("catalog"):
            continue
        rel = str(p.relative_to(AGENT)).replace("\\", "/")
        if rel.startswith(("data/reservations/", "data/sealed/", "data/memory/", "data/test_")):
            continue
        d = describe(p)
        d["writer"] = sorted({t for w, ts in writers.items() for t in ts if rel == w or rel.startswith(w + "/")})
        d["readers"] = sorted(t for t, src in sources.items() if p.name in src and t not in d["writer"])
        d["hints"] = hint(d)
        items.append(d)
    for folder in ("data/reservations", "data/sealed", "data/memory"):
        f = AGENT / folder
        if f.exists():
            items.append({"path": folder + "/", "files": sum(1 for _ in f.iterdir()), "writer": writers.get(folder, []), "hints": []})
    (AGENT / "data" / "catalog.json").write_text(json.dumps({"built": int(time.time()), "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")

    out = [f"# 데이터 목록 (운영자 스크립트가 매시간 갱신, {time.strftime('%m-%d %H:%M')}). 자세한 표 구조: data/catalog.json"]
    for d in sorted(items, key=lambda d: -(d.get("mb") or 0)):
        shape = ""
        if "rows" in d:
            shape = f"{d['rows']}줄"
        elif "tables" in d:
            shape = ", ".join(f"{t}({v['rows']})" for t, v in d["tables"].items())
        elif "top" in d:
            shape = ", ".join(f"{k}:{v}" for k, v in list(d["top"].items())[:4])
        elif "files" in d:
            shape = f"파일 {d['files']}개"
        size = f"{d['mb']}MB, {d['age_min']}분 전" if "mb" in d else ""
        line = f"- {d['path']} [{size}] {shape} | 쓰기:{','.join(d['writer']) or '-'} 읽기:{','.join(d.get('readers', [])) or '-'}"
        if d["hints"]:
            line += " | ⚠ " + "; ".join(d["hints"])
        out.append(line)
    (AGENT / "data" / "CATALOG.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
