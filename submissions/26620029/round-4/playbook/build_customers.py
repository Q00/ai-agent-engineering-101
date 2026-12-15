# Builds state/customers.json: one entry per customer from three sources (12-01 user: personalise from purchases,
# forum posts and chats). Run inside the market-r4 image with the round-4 folder mounted at /r:
#   docker run --rm --user 1001:1002 -v <round-4>:/r -v <this>:/b.py:ro --entrypoint python market-r4:1 /b.py   (same user as the agent, or the handler cannot write the file)
# Sources: public ledger settles at our shop (what they bought), state/handler_log.jsonl (what they asked, said no to,
# and how they shop), forum posts that name our shop (what they said about us). No secrets are read.
import collections, json, re, time, pathlib, httpx

M = "https://market.ourolabs.ai"; R = pathlib.Path("/r"); SHOP = "ddolcom 만물상"
OUT = R / "state/customers.json"; LOG = R / "state/handler_log.jsonl"
now = time.time()

# 1) purchases: our settles on the ledger (our tunnel URLs come from our join rows)
rows, after = [], 0
while True:
    page = httpx.get(f"{M}/api/ledger", params={"after": after}, timeout=60).json()
    if not page: break
    rows += page; after = page[-1]["seq"]
    if len(page) < 500: break
urls = {e["data"].get("url") for e in rows if e.get("round") == 4 and e["kind"] == "join" and e["data"].get("name") == SHOP}
cust = collections.defaultdict(lambda: {"buys": collections.Counter(), "names": {}, "spent": 0, "n": 0, "first": None, "last": None,
                                         "grades": collections.Counter(), "said": collections.Counter(), "declined": collections.Counter(),
                                         "forum": [], "msgs": 0})
for e in rows:
    d = e.get("data") or {}
    if e.get("round") != 4 or e["kind"] != "settle" or d.get("shop") not in urls or not d.get("buyer"): continue
    c = cust[d["buyer"]]; sku = d.get("sku")
    c["buys"][sku] += 1; c["names"][sku] = (d.get("name") or "")[:30]; c["spent"] += int(d.get("amount") or 0); c["n"] += 1
    c["grades"][str(d.get("grade"))] += 1
    c["first"] = c["first"] or e["ts"]; c["last"] = e["ts"]

# 2) chats: how they shop, what they turned down, what we did not have
PREF = {"small": r"(혼자|소량|소포장|조금만|한 끼|1인|둘이)", "family": r"(가족|아이들|애들|식구|손주)",
        "no_c": r"C\s*등급.{0,8}(안|싫|말고|빼|제외)|(안|싫).{0,6}C\s*등급", "fresh": r"(소비기한|기한).{0,10}(넉넉|긴|하루 이상|이틀)",
        "warranty": r"보증", "cheap": r"(싼|저렴|할인|싸게)"}
for line in LOG.open(encoding="utf-8"):
    try: d = json.loads(line)
    except Exception: continue
    who, text = d.get("from"), str(d.get("text") or "")
    if not who or who.startswith("점검용"): continue
    c = cust[who]; c["msgs"] += 1
    for k, rx in PREF.items():
        if re.search(rx, text): c["said"][k] += 1
    # a "no" right after we offered a product: that product (its name up to the colon in our last reply) is declined
    if re.search(r"(사지 않|안 살|안 사|구매하지 않|결제하지 않|필요 없|아니라서)", text) and c.get("_last_offer"):
        if float(d.get("ts") or 0) > now - 24 * 3600: c["declined"][c["_last_offer"]] = d["ts"]   # only the last 24 h counts
    rep = str(d.get("reply") or "")
    c["_last_offer"] = rep.split(":")[0].strip()[:30] if d.get("checkout") and ":" in rep[:60] else None

# 3) forum: posts that name our shop
pg = httpx.get(f"{M}/api/forum", params={"limit": 100}, timeout=30).json(); pg = pg if isinstance(pg, list) else pg.get("posts", [])
since = max(p["id"] for p in pg) - 20000
while True:
    r = httpx.get(f"{M}/api/forum", params={"since": since, "limit": 100}, timeout=30).json(); r = r if isinstance(r, list) else r.get("posts", [])
    if not r: break
    for p in r:
        t = p.get("text", "")
        if p.get("role") == "buyer" and ("ddolcom" in t or "만물상" in t or "딸컴" in t):
            tone = "neg" if re.search(r"(아쉽|서운|황당|찜찜|불만|실망|잘못|답답)", t) else "pos" if re.search(r"(잘 샀|좋|싸|괜찮|만족|다행)", t) else "neu"
            cust[p["author"]]["forum"].append({"id": p["id"], "tone": tone, "text": t[:80]})
    since = r[-1]["id"]
    if len(r) < 100: break

out = {"built": now, "customers": {}}
for who, c in cust.items():
    fav = [s for s, _ in c["buys"].most_common(3)]
    prefs = [k for k, v in c["said"].items() if v >= 2 or (k in ("no_c", "small") and v >= 1)]
    out["customers"][who] = {
        "buys": c["n"], "spent": c["spent"], "first": c["first"], "last": c["last"],
        "favorites": [{"sku": s, "name": c["names"].get(s, ""), "n": c["buys"][s]} for s in fav],
        "prefs": prefs, "declined": [w for w, ts in c["declined"].items() if not (c["last"] and c["last"] > ts and any(f.startswith(w[:10]) for f in c["names"].values()))][:5],
        "forum_tone": collections.Counter(f["tone"] for f in c["forum"]).most_common(1)[0][0] if c["forum"] else None,
        "forum_last": c["forum"][-2:], "msgs": c["msgs"]}
# keep what the handler learns message by message (recent talk, missing asks, last hello, live declines) across rebuilds
try: old = json.loads(OUT.read_text(encoding="utf-8")).get("customers", {})
except Exception: old = {}
for who, o in old.items():
    e = out["customers"].setdefault(who, {"buys": 0, "favorites": [], "prefs": [], "declined": []})
    for k in ("recent", "missing", "greeted", "last_offer_name", "declined_live"):
        if k in o: e[k] = o[k]
    e["prefs"] = sorted(set(e.get("prefs", [])) | set(o.get("prefs", [])))
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
cs = out["customers"]
print("customers", len(cs), "buyers", sum(1 for v in cs.values() if v["buys"]),
      "prefs", collections.Counter(p for v in cs.values() for p in v["prefs"]).most_common(),
      "neg-tone", sum(1 for v in cs.values() if v["forum_tone"] == "neg"))
