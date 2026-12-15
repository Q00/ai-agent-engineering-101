#!/usr/bin/env python3
"""Read-only SQL on the market database (ops/market_db.py's SQLite: ledger, shops, catalog, gas) for the investigator.

    .venv/bin/python ops/query.py "select kind, count(*) from ledger where ts > strftime('%s','now') - 3600 group by kind"
    .venv/bin/python ops/query.py --schema

The database is opened read-only (mode=ro), so a query cannot change anything. Rows print as JSON lines (at most
--limit, default 200). Ledger rows: ts, kind (join, order, settle, supply, expire, grant), round, data (JSON text:
settle has shop URL, buyer, sku/item, amount, unit, grade; supply has shop name, sku, total, units).
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sql", nargs="?")
    ap.add_argument("--schema", action="store_true")
    ap.add_argument("--limit", type=int, default=200)
    a = ap.parse_args()
    cfg = S.config()
    path = market_db.db_path(cfg) if hasattr(market_db, "db_path") else None
    if path is None:
        con = market_db.connect(cfg)
        path = con.execute("pragma database_list").fetchone()[2]
        con.close()
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    if a.schema or not a.sql:
        for r in con.execute("select sql from sqlite_master where type='table'"):
            print(r[0])
        return
    for i, r in enumerate(con.execute(a.sql)):
        if i >= a.limit:
            print(f"... (more rows; raise --limit)")
            break
        print(json.dumps(dict(r), ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
