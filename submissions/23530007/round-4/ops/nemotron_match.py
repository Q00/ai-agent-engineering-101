#!/usr/bin/env python3
"""Who our customers are (user 11-26 23:30 KST: "nemotron korean persona 데이터를 활용해서 각 유저를 유추할 수 없을까?").

The market's villagers are built from NVIDIA's public Nemotron-Personas-Korea dataset (1M synthetic personas; uuid,
persona texts, sex, age, family_type, housing_type, occupation, district, ...). A villager is named "<이름>-<4 hex>"
(e.g. 신태영-4431). This matches each villager to the dataset row whose uuid starts or ends with those 4 hex digits and
whose persona text names the same person, and stores the result in market.db table customer_persona.

    .venv/bin/python ops/nemotron_match.py [--data ~/.cache/nemotron-ko]     match every known villager (writes the table)
    .venv/bin/python ops/nemotron_match.py --show 신태영-4431                  print one match

The parquet files (public, ~2 GB) live outside the repo in ~/.cache/nemotron-ko. Only public data is read; nothing about
the shop leaves the machine.
"""
import argparse
import json
import re
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

COLS = ["uuid", "persona", "professional_persona", "family_persona", "culinary_persona", "hobbies_and_interests_list",
        "sex", "age", "marital_status", "family_type", "housing_type", "education_level", "occupation", "district", "province"]


def villagers(db):
    names = set()
    for t, col in (("customer_profile", "name"), ("customer_presence", "name")):
        try:
            names |= {r[0] for r in db.execute(f"select distinct {col} from {t}") if r[0]}
        except sqlite3.Error:
            pass
    return sorted(n for n in names if re.match(r"^.+-[0-9a-f]{4}$", n))


def match(data_dir, names):
    import pyarrow.parquet as pq
    want = defaultdict(list)                              # 4-hex -> [(full name, person name)]
    for n in names:
        person, tag = n.rsplit("-", 1)
        want[tag].append((n, person))
    found = defaultdict(list)                             # full name -> [(kind, row)]
    files = sorted(Path(data_dir).expanduser().glob("*.parquet"))
    for f in files:
        t = pq.read_table(f, columns=COLS)
        rows = t.to_pylist()
        for r in rows:
            u = (r.get("uuid") or "").replace("-", "").lower()
            for kind, tag in (("prefix", u[:4]), ("suffix", u[-4:])):
                for full, person in want.get(tag, ()):
                    if person in (r.get("persona") or "") or person in (r.get("professional_persona") or "") \
                            or person in (r.get("family_persona") or ""):
                        found[full].append((kind, r))
        print(f"{f.name}: {len(rows)} rows, matched so far {sum(1 for v in found.values() if v)}", flush=True)
    return found


def store(db, found):
    db.execute("""create table if not exists customer_persona (name text primary key, uuid text, match text, sex text, age int,
                  marital text, family_type text, housing text, education text, occupation text, district text, province text,
                  persona text, professional text, family text, culinary text, hobbies text, updated real)""")
    now = time.time()
    n = 0
    for full, hits in found.items():
        if not hits:
            continue
        kinds = {k for k, _ in hits}
        uniq = {r["uuid"]: (k, r) for k, r in hits}
        k, r = next(iter(uniq.values()))
        how = ("unique " if len(uniq) == 1 else f"ambiguous({len(uniq)}) ") + "/".join(sorted(kinds))
        db.execute("insert or replace into customer_persona values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (full, r["uuid"], how, r.get("sex"), r.get("age"), r.get("marital_status"), r.get("family_type"),
                    r.get("housing_type"), r.get("education_level"), r.get("occupation"), r.get("district"), r.get("province"),
                    r.get("persona"), r.get("professional_persona"), r.get("family_persona"), r.get("culinary_persona"),
                    r.get("hobbies_and_interests_list"), now))
        n += 1
    db.commit()
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default="~/.cache/nemotron-ko")
    ap.add_argument("--show")
    a = ap.parse_args()
    cfg = S.config()
    db = sqlite3.connect(cfg["state_dir"] / "market.db")
    db.row_factory = sqlite3.Row
    if a.show:
        r = db.execute("select * from customer_persona where name=?", (a.show,)).fetchone()
        print(json.dumps(dict(r) if r else None, ensure_ascii=False, indent=1))
        sys.exit(0)
    names = villagers(db)
    print(f"{len(names)} villagers to match", flush=True)
    found = match(a.data, names)
    n = store(db, found)
    amb = sum(1 for v in found.values() if len({r['uuid'] for _, r in v}) > 1)
    print(json.dumps({"villagers": len(names), "matched": n, "ambiguous": amb, "unmatched": len(names) - n}, ensure_ascii=False))
