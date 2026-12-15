#!/usr/bin/env python3
"""What customers asked US for, by product (owner 11-27 23:00: "최근 문의를 바탕으로 재고를 신선하면서 넓고 얇게, 잘 팔리는 건
더 두껍게").

Only 6% of the request log carried a product code, so asked-for items were mostly invisible to stocking. This reads the
customer's own words (state/replies.jsonl "q", the first 120 characters of each message, operator probes excluded) for
the last `hours` and maps them to catalog SKUs:
  - first the owner's alias words (state/aliases.json "word": 계란, 총각김치, 고등어 ...), longest word first;
  - then the core nouns of every catalog name (ops/aliases.core_words), so items we do not hold are found too;
  - a word that names several SKUs goes to the one the market sold most in 24 h (what customers usually mean), and is
    dropped when none of them sold (too vague to stock);
  - modifier and non-product words (aliases MODIFIERS, reply_dict NOT_PRODUCT_WORDS) never count.
Writes state/asks.json {"built_at", "hours", "sku": {sku: {"askers": n, "words": [...]}}}; watch rebuilds it with the
reply dictionary. ops/depth.py flow.ask_keep reads it.
    .venv/bin/python ops/asks.py          build and print the top asked SKUs
"""
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402
from aliases import MODIFIERS, core_words  # noqa: E402
from reply_dict import NOT_PRODUCT_WORDS  # noqa: E402

GENERIC = 3
# verbs, adverbs and shipping/marketing words that sit in catalog names but never name a product
STOP = re.compile(r"(먹는|바로|않고|않은|품은|하우스|무료배송|배송|냉동|냉장|본사|공식|정품|인기|용량업|가득|든든|듬뿍|한끼|간편|"
                  r"저칼로리|대용|식사|선물|특가|행사|당일|수확|산지|직송|국내|해외|오리지널|플레인|담백|고소|달콤|매콤|"
                  r"맛있는|맛|용|개입|세트|골라담기|노르웨이산|전라도|동서|샘표|해찬들|비비고|후디스|오뚜기|농심)")
PROBE = re.compile(r"^(운영|처분|새손님|점검|서명|첫손님|순서|다품목|신선점검|처분가점검|새손님cfit)")


def build(cfg, hours=12, now=None):
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    names = {s: n for s, n in db.execute("select sku, name from catalog")}
    pop = Counter()
    for (x,) in db.execute("select data from ledger where kind='settle' and ts>=?", (now - 86400,)):
        d = json.loads(x)
        if d.get("sku"):
            pop[d["sku"]] += 1
    db.close()
    ali = S.read_json(cfg["dir"] / "state" / "aliases.json", {}) or {}
    bad = set(MODIFIERS) | set(NOT_PRODUCT_WORDS)
    word = {}
    for w, ss in (ali.get("word") or {}).items():
        if w not in bad and len(w.replace(" ", "")) >= 2 and not STOP.search(w):
            word.setdefault(w.replace(" ", ""), set()).update(ss)
    owner_words = set(word)
    cw = {}
    for s, n in names.items():
        for w in core_words(n):
            if w not in bad and len(w) >= 2 and not STOP.search(w):
                cw.setdefault(w, set()).add(s)
    for w, ss in cw.items():
        # a catalog word in more than GENERIC names ("김치", "냉동", "플레인") names a kind, not a product
        if w not in owner_words and len(ss) <= GENERIC:
            word.setdefault(w, set()).update(ss)
    # a word maps to the SKU the market sells most; vague words (no sales among them) are dropped
    best = {}
    for w, ss in word.items():
        top = max(ss, key=lambda s: pop[s])
        if pop[top] or w in owner_words:
            best[w] = top
    keys = sorted(best, key=lambda w: -len(w))
    asked, words = {}, {}
    for line in open(cfg["dir"] / "state" / "replies.jsonl", "rb"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("t", 0) < now - hours * 3600 or PROBE.match(str(r.get("who") or "")):
            continue
        q = re.sub(r"G[0-9a-f]{8}", " ", str(r.get("q") or "")).replace(" ", "")
        taken = q
        for w in keys:
            if w in taken:
                s = best[w]
                asked.setdefault(s, set()).add(r.get("who"))
                words.setdefault(s, set()).add(w)
                taken = taken.replace(w, "#")
        for code in re.findall(r"G[0-9a-f]{8}", str(r.get("q") or "")):
            if code in names:
                asked.setdefault(code, set()).add(r.get("who"))
    out = {"built_at": int(now), "hours": hours,
           "sku": {s: {"askers": len(v), "words": sorted(words.get(s, []))[:4]} for s, v in
                   sorted(asked.items(), key=lambda kv: -len(kv[1]))}}
    p = cfg["dir"] / "state" / "asks.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)
    return out, names


if __name__ == "__main__":
    o, names = build(S.config())
    print(f"{len(o['sku'])} SKUs asked in {o['hours']} h")
    for s, v in list(o["sku"].items())[:40]:
        print(f"  {v['askers']:3d}  {names.get(s, s)[:30]:30s} {v['words']}")
