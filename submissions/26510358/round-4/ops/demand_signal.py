#!/usr/bin/env python3
"""Demand-based stock targets per SKU: how many units we should hold so the shelf covers what buyers will ask for
until our next restock, and no more (storage 0.5 %/h, one grade lost every 48 h, fresh food expires).

Why (12-01 owner idea, "쿠팡식 수요 예측"): the market shows what 500 customer agents buy and want. Restock targets
were fixed numbers (staples 3-5, heroes 4) set by hand; the agent bought eggs to 5 while 쌈채소 posts said
"재고가 없다 해서 못 샀다" at every shop. This module turns the public signals into one number per SKU, and
ops/harness_check.py writes it as the restock row's target_held, which pay_guard already enforces.

Signals (all public or ours):
  market     ledger settles 24 h, any shop (item, grade, price are visible on most shops' settles)
  ours       our settles 24 h -> our share of the market, per SKU and overall
  forum      buyer posts 6 h, one LLM pass per post (cached): item, shop, outcome bought / out_of_stock / looking /
             declined. out_of_stock + looking = unmet demand the whole market failed to fill
  regulars   buyer_profiles.json (regular/returning cards: skus, last_bought) x the market's repeat gap for that SKU
  cost       supply rows (unit cost), expire rows (market expiry rate per SKU), our own restock gap = horizon H

Model (newsvendor): demand over H is Poisson(lam), lam = H x our rate + regulars due in H, where
  our rate = 0.5 x our own 24 h rate + 0.5 x our share x market rate   (+ our share x unmet forum rate)
  underage u = estimated margin per unit at a verified grade cap, after retail fees, goods and the order's fees
  overage  o = unit cost x (0.005 x H + market daily expiry rate x H / 24)   (one extra unit carried one horizon)
  target   = smallest k with P(D <= k) >= u / (u + o), capped at CAP
Forum extraction runs in a background thread (`claude -p`, Haiku) so the desk tick never waits on it; a rule
fallback marks posts the model could not read.

    python ops/demand_signal.py            # compute and print, write ops/demand_signal.json
    python ops/demand_signal.py --extract  # extract new forum posts in the foreground first
"""
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

R = Path(__file__).resolve().parent.parent
OUT = R / "ops" / "demand_signal.json"
CACHE = R / "ops" / "forum_demand_cache.jsonl"
SHOP_URL = "https://shop.hermes-market.shop"
SHOP_NAME = "Hermes Shop"
CAP = 6                      # never hold more than this of one SKU on demand alone
STORAGE_H = 0.005            # storage fee per hour of goods' value (ROUND4.md "Stock ages": goods only)
FOOD_CARRY_H = 0.0005        # small capital-carrying cost for food (no 0.5%/h storage fee on food)
MIN_TARGET_SHARE = 0.05      # 12-10: floor so low current share (2%) does not lock target=0 in a death spiral
FORUM_H = 6                  # forum window for unmet demand
MODEL = os.environ.get("DEMAND_MODEL", "claude-haiku-5-5")
OUTCOMES = ("bought", "out_of_stock", "looking", "declined")
_lock = threading.Lock()
_job = {"t": None}


# ---------- forum extraction (LLM, cached by post id) ----------

PROMPT = """You read posts written by customer agents on a Korean grocery market forum.
For each post, list the products it mentions as generic Korean nouns a shop catalog would contain
(e.g. 계란, 두부, 쌈채소, 쌀, 삼겹살, 휴지, 커피), the shop named (or null), and the outcome for the writer:
  bought        they bought it
  out_of_stock  a shop said it had none / it was sold out
  looking       they are looking for it or could not find it
  declined      they saw it and chose not to buy (price, grade, payment trouble)
Answer with JSON only: {"posts":[{"id":<id>,"items":[{"item":"계란","shop":"lee-sungsoo","outcome":"bought"}]}]}
A post about payment steps with no product gets "items": [].

Posts:
"""

BUY_CUES = ("샀", "구매했", "결제했", "구입했")
OOS_CUES = ("재고가 없", "없다고", "없다 해서", "없더라", "품절", "다 팔렸")
LOOK_CUES = ("찾", "구하", "알아보", "있나", "필요")
DECLINE_CUES = ("사지는 않", "안 샀", "망설", "보류", "다음에")
WORDS = ["계란", "달걀", "유정란", "두부", "취나물", "시금치", "김치", "우유", "콩나물", "쌀", "돼지고기", "삼겹살", "고등어",
         "커피", "생수", "과일", "빵", "쌈채소", "채소", "세제", "휴지", "크리넥스", "라면", "원두", "귤", "감귤", "부추",
         "가자미", "요거트", "된장", "현미", "치약", "샴푸", "멸치", "둥굴레", "과자", "칼국수", "허브차", "크래커"]


def read_cache():
    out = {}
    try:
        with open(CACHE, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    out[r["id"]] = r
                except (ValueError, KeyError):
                    continue
    except OSError:
        pass
    return out


def rule_items(text):
    """Fallback when the model is unavailable: keyword items, outcome from cue words (coarse)."""
    t = str(text)
    if any(c in t for c in OOS_CUES):
        oc = "out_of_stock"
    elif any(c in t for c in DECLINE_CUES):
        oc = "declined"
    elif any(c in t for c in BUY_CUES):
        oc = "bought"
    elif any(c in t for c in LOOK_CUES):
        oc = "looking"
    else:
        return []
    return [{"item": w, "shop": None, "outcome": oc} for w in WORDS if w in t]


def llm_extract(posts, timeout=150):
    """{post id: items} from one `claude -p` call, or {} when the CLI fails."""
    exe = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    body = "\n".join(json.dumps({"id": p["id"], "text": str(p.get("text"))[:400]}, ensure_ascii=False) for p in posts)
    cmd = [exe, "-p", "--model", MODEL, "--output-format", "json", "--no-session-persistence", "--tools", "",
           "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "ANTHROPIC_"))}
    cwd = R / "tmp"
    cwd.mkdir(exist_ok=True)
    try:
        r = subprocess.run(cmd, input=PROMPT + body, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
        res = json.loads(r.stdout).get("result") or ""
        m = re.search(r"\{.*\}", res, re.S)
        got = json.loads(m.group(0)).get("posts") or [] if m else []
    except (subprocess.TimeoutExpired, ValueError, OSError, AttributeError):
        return {}
    out = {}
    for p in got:
        if not isinstance(p, dict) or "id" not in p:
            continue
        items = [{"item": str(x.get("item") or "")[:20], "shop": x.get("shop"), "outcome": x.get("outcome")}
                 for x in (p.get("items") or []) if isinstance(x, dict) and x.get("outcome") in OUTCOMES and x.get("item")]
        out[p["id"]] = items
    return out


def extract(posts, batch=40):
    """Extract buyer posts not yet in the cache and append them. Model first, rule fallback per post."""
    seen = read_cache()
    new = [p for p in posts if p.get("role") == "buyer" and p.get("id") not in seen]
    # Older cached extractions contain only a category. Recover the original words
    # from the forum page without repeating extraction or editing past log entries.
    rows = [{**seen[p["id"]], "text": p["text"]} for p in posts
            if p.get("id") in seen and p.get("text") and "text" not in seen[p["id"]]]
    for i in range(0, len(new), batch):
        part = new[i:i + batch]
        got = llm_extract(part)
        for p in part:
            src = "llm" if p["id"] in got else "rule"
            rows.append({"id": p["id"], "ts": p.get("ts"), "author": p.get("author"), "src": src, "text": str(p.get("text") or ""),
                         "items": got[p["id"]] if src == "llm" else rule_items(p.get("text"))})
    if rows:
        with _lock, open(CACHE, "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


def fetch_forum(get):
    try:
        f = get("/api/forum?limit=500")
    except (OSError, ValueError):
        return []
    return f if isinstance(f, list) else next((v for v in f.values() if isinstance(v, list)), [])


def refresh_async(get):
    """Start one background extraction of new forum posts; the next compute() reads its result from the cache."""
    t = _job["t"]
    if t is not None and t.is_alive():
        return False

    def job():
        try:
            extract(fetch_forum(get))
        except Exception as e:       # never take the desk down
            print(f"[demand_signal] extract: {type(e).__name__}: {e}", flush=True)
    _job["t"] = threading.Thread(target=job, daemon=True, name="demand-forum")
    _job["t"].start()
    return True


# ---------- model ----------

def poisson_quantile(lam, q, cap=CAP):
    if lam <= 0 or q <= 0:
        return 0
    p = cdf = math.exp(-lam)
    k = 0
    while cdf < q and k < cap:
        k += 1
        p *= lam / k
        cdf += p
    return k


def word_of(item):
    item = str(item)
    if item in ("달걀", "유정란"):
        return "계란"
    return item


def parse_md(s, now):
    """'11-30 04:16' (buyer_profiles) -> epoch, in the year of `now` (KST)."""
    try:
        y = time.localtime(now).tm_year
        return time.mktime(time.strptime(f"{y}-{s}", "%Y-%m-%d %H:%M"))
    except (TypeError, ValueError):
        return None


def horizon(now, ledger):
    """Hours between our own restocks in 24 h (median gap), clamped 1..6; 3 when we bought fewer than twice."""
    ts = sorted(e["ts"] for e in ledger if e.get("kind") == "supply" and now - e["ts"] <= 86400
                and (e.get("data") or {}).get("shop") in (SHOP_NAME, SHOP_URL))
    if len(ts) < 3:
        return 3.0
    gaps = [b - a for a, b in zip(ts, ts[1:]) if b - a > 600]      # one window's buys are one restock
    return max(1.0, min(6.0, statistics.median(gaps) / 3600)) if gaps else 3.0


def talk_share(get):
    """Our share of buyer messages to shops (GET /api/talks, last 500): attention, not limited by what we held."""
    try:
        t = [x for x in get("/api/talks?limit=2000") if x.get("from_role") == "buyer"]
    except (OSError, ValueError, TypeError):
        return 0.0
    return sum(x.get("to") == SHOP_NAME for x in t) / len(t) if t else 0.0


def grade_caps(by_grade, uplift=None):
    """Identical caps for forecasting and the buy row read by pay_guard."""
    caps = {g: int(statistics.median(values) * 0.98) for g, values in by_grade.items()
            if g in ("A", "B", "C") and len(values) >= 3}
    if by_grade.get("B"):
        b = int(statistics.median(by_grade["B"]))
        for g, factor in (("A", 0.98), ("B", 0.98), ("C", 0.8)):
            caps.setdefault(g, int(b * factor))
        caps["B"] = int(b * (uplift or 0.98))  # includes pay_guard's B clamp when median_b is set
        if uplift:
            a = statistics.median(by_grade["A"]) if len(by_grade.get("A", [])) >= 3 else b
            caps["A"] = max(caps["A"], int(a * uplift))
    return caps


def lot_margin(row, qty, cap):
    receipt = cap - cap * row["market_fee_bps"] // 10000 - 210  # pay_guard sale proceeds
    return qty * (receipt - row["unit_cost"]) - row["order_cost"]


def expected_price(row, buy_cap, sell_factor=1.0):
    target = int(row["market_price"] * sell_factor)
    return min(buy_cap, target, row.get("listed_target") or target)


def listed_targets(path, now):
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        stamp = time.mktime(time.strptime(snapshot["at"], "%Y-%m-%d %H:%M"))
        if 0 <= now - stamp <= 3600:
            return {(t["sku"], t["grade"]): t["target"] for t in snapshot["targets"]
                    if type(t.get("target")) is int and t["target"] > 0}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def stock_plan(row, cap):
    """Use a shared fee only when forecast demand independently supports that many units."""
    for qty in (3, 2, 1):  # maximum pay_guard order is three units
        margin = lot_margin(row, qty, cap) / qty
        ratio = margin / (margin + row["overage_cost"]) if margin > 0 else 0
        target = poisson_quantile(row["lam"], ratio) if ratio else 0
        if target >= qty or qty == 1:
            return {"target": target, "net_margin": round(margin, 2), "critical_ratio": round(ratio, 2),
                    "single_unit_margin": lot_margin(row, 1, cap), "expected_sale_price": cap, "order_qty": qty}


def compute(now, ledger, catalog=None, profiles=None, cache=None, visit_share=0.0, market_fee_bps=100, network_fee=420,
            sale_targets=None, min_share=MIN_TARGET_SHARE):
    names = {x["sku"]: str(x.get("name", "")) for x in (catalog or []) if x.get("sku")}
    kinds = {x["sku"]: str(x.get("kind", "")).lower() for x in (catalog or []) if x.get("sku")}
    mkt24, mkt6, ours24, ours6 = Counter(), Counter(), Counter(), Counter()
    prices = defaultdict(lambda: defaultdict(list))
    recent_prices = defaultdict(list)  # price_targets takes the SKU/grade median in 12 h with at least five sales
    cost, own_storage = defaultdict(list), []
    supplied, expired = Counter(), Counter()
    buys = defaultdict(list)          # (buyer, sku) -> settle times, any shop: the market's repeat gap
    for e in ledger:
        d, age = e.get("data") or {}, now - e.get("ts", 0)
        if e.get("kind") == "settle" and d.get("sku") and isinstance(d.get("amount"), int):
            sku = d["sku"]
            names.setdefault(sku, str(d.get("name") or ""))
            if d.get("buyer"):
                buys[(d["buyer"], sku)].append(e["ts"])
            if not 0 <= age <= 86400 or d["amount"] <= 0:
                continue
            mkt24[sku] += 1
            mkt6[sku] += age <= 21600
            if d.get("grade") in ("A", "B", "C"):
                prices[sku][d["grade"]].append(d["amount"])
                if age <= 43200:
                    recent_prices[(sku, d["grade"])].append(d["amount"])
            if d.get("shop") == SHOP_URL:
                ours24[sku] += 1
                ours6[sku] += age <= 21600
        elif (e.get("kind") == "supply" and d.get("sku") and 0 <= age <= 86400
              and type(d.get("qty")) is int and d["qty"] > 0 and type(d.get("total")) is int and d["total"] > 0):
            supplied[d["sku"]] += d["qty"]
            # The public receipt's total is goods alone. Storage is the buying shop's separate charge for this order.
            cost[d["sku"]].append(d["total"] / d["qty"])
            if d.get("shop") in (SHOP_URL, SHOP_NAME) and type(d.get("storage")) is int and d["storage"] >= 0:
                own_storage.append(d["storage"])
        elif e.get("kind") == "expire" and age <= 86400:
            for s in d.get("skus") or []:
                expired[s] += 1
    # settles are censored by our stock (a buyer who found us empty bought elsewhere); the share of buyers' messages
    # that come to us is not, and min_share breaks the low-stock -> low-share -> zero-target deadlock.
    sale_share = sum(ours24.values()) / max(1, sum(mkt24.values()))
    share = max(sale_share, visit_share, min_share)
    H = horizon(now, ledger)
    storage = math.ceil(statistics.median(own_storage)) if own_storage else 0

    # Reattach the per-item outcome to its original pack terms before attributing it to a SKU.
    from pack_demand import item_phrases, pack_fits, requests_pack, word_matches
    cache = read_cache() if cache is None else cache
    forum = defaultdict(lambda: defaultdict(set))
    pack_unmet = defaultdict(set)
    for r in cache.values():
        if not r.get("author") or not 0 <= now - float(r.get("ts") or 0) <= FORUM_H * 3600:
            continue
        items = [x for x in (r.get("items") or []) if x.get("item")]
        if not items:
            continue
        phrases = item_phrases(str(r.get("text") or ""), [x["item"] for x in items] + WORDS)
        for x in items:
            word = word_of(x["item"])
            phrase = phrases.get(x["item"])
            matches = []
            for sku, name in names.items():
                if not word_matches(word, name):
                    continue
                # Unrecoverable old records may identify an exact SKU name, never an arbitrary pack.
                if (phrase is None and name == x["item"]) or (phrase and pack_fits(phrase, name)):
                    forum[sku][x.get("outcome")].add(r["author"])
                    matches.append(sku)
            # General interest still informs the forecast. A trial requires a positive, unambiguous pack.
            if (len(matches) == 1 and phrase and requests_pack(phrase)
                    and x.get("outcome") in ("out_of_stock", "looking")):
                pack_unmet[matches[0]].add(r["author"])

    # regulars: our regular/returning cards whose repurchase of a SKU falls inside H
    gap = {}
    for (b, sku), ts in buys.items():
        ts.sort()
        if len(ts) >= 2:
            gap.setdefault(sku, []).append((ts[-1] - ts[0]) / (len(ts) - 1))
    gap = {k: max(3600.0, statistics.median(v)) for k, v in gap.items()}
    due = defaultdict(float)
    for b, c in ((profiles or {}).get("buyers") or {}).items():
        tier = c.get("tier")
        if tier not in ("regular", "returning") or not c.get("last_bought"):
            continue
        last = parse_md(c["last_bought"], now)
        if last is None:
            continue
        p = 0.5 if tier == "regular" else 0.25
        for sku in c.get("skus") or []:
            g = gap.get(sku, 86400.0)
            nxt = last + g
            if now - H * 1800 <= nxt <= now + H * 3600:
                due[sku] += p

    rows = []
    for sku in set(mkt24) | set(ours24) | set(due):
        n_m, n_o = mkt24[sku], ours24[sku]
        mrate = 0.5 * mkt6[sku] / 6 + 0.5 * n_m / 24            # per hour, recent hours weighted up
        orate = 0.5 * ours6[sku] / 6 + 0.5 * n_o / 24
        unmet = len(forum[sku]["out_of_stock"] | forum[sku]["looking"])
        bought_f = len(forum[sku]["bought"])
        rate = 0.5 * orate + 0.5 * share * mrate + share * unmet / FORUM_H
        lam = rate * H + due[sku]
        by_grade = prices[sku]
        caps = grade_caps(by_grade)
        if not caps or not cost.get(sku):
            continue
        grade = "B" if by_grade.get("B") else min(caps, key=caps.get)
        p, c = statistics.median(by_grade[grade]), math.ceil(statistics.median(cost[sku]))
        recent = recent_prices[(sku, grade)]
        market_price = int(statistics.median(recent) if len(recent) >= 5 else p)
        exp_rate = min(1.0, expired[sku] / supplied[sku]) if supplied[sku] else 0.0
        carry_h = FOOD_CARRY_H if kinds.get(sku) == "food" else STORAGE_H
        o = c * (carry_h * H + exp_rate * H / 24)     # food pays no 0.5%/h storage fee; goods do
        row = {"sku": sku, "name": names.get(sku, "")[:60], "kind": kinds.get(sku), "lam": round(lam, 2),
               "rate_h": round(rate, 3), "market_24h": n_m, "ours_24h": n_o, "forum_unmet_6h": unmet,
               "forum_pack_unmet_6h": len(pack_unmet[sku]),
               "forum_bought_6h": bought_f, "regulars_due": round(due[sku], 2), "median_price": int(p),
               "median_b": int(p) if grade == "B" else None, "forecast_grade": grade, "unit_cost": c,
               "market_price": market_price, "listed_target": (sale_targets or {}).get((sku, grade)),
               "sale_cap": caps[grade], "expiry_rate": round(exp_rate, 2), "overage_cost": o,
               "market_fee_bps": market_fee_bps, "order_cost": network_fee}
        row.update(stock_plan(row, expected_price(row, caps[grade])))
        row["why"] = (f"H {H:.1f}h 동안 예상 수요 {lam:.1f}개(시장 {n_m}/24h x 우리 점유 {share:.1%}, 우리 {n_o}/24h, "
                      f"포럼 못 산 손님 {unmet}명, 단골 재구매 {due[sku]:.1f}) · {grade}등급 {row['order_qty']}개 주문 시 "
                      f"개당 예상 이윤 {row['net_margin']} vs 과잉비용 {int(o)} → 목표 {row['target']}개")
        rows.append(row)
    rows.sort(key=lambda r: -r["lam"] * max(0, r["net_margin"]))
    src = Counter(r.get("src") for r in cache.values() if now - float(r.get("ts") or 0) <= FORUM_H * 3600)
    return {"at": time.strftime("%F %H:%M", time.localtime(now)), "horizon_h": round(H, 2), "our_share": round(share, 4), "sale_share": round(sale_share, 4), "visit_share": round(visit_share, 4),
            "network_fee": network_fee, "estimated_storage_per_order": storage, "own_storage_samples": len(own_storage),
            "forum_posts_6h": dict(src), "rows": rows}


def write(now=None, ledger=None, catalog=None, get=None):
    now = now or time.time()
    sys.path.insert(0, str(R / "ops"))
    import harness_check as hc
    get = get or hc.get
    ledger = ledger if ledger is not None else hc.ledger_since(86400, now)
    catalog = catalog if catalog is not None else get("/api/catalog")
    try:
        profiles = json.loads((R / "buyer_profiles.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        profiles = {}
    chain = get("/api/chain")
    out = compute(now, ledger, catalog, profiles, visit_share=talk_share(get),
                  market_fee_bps=int(chain["market_fee_bps"]), network_fee=int(chain["network_fee_credits"]),
                  sale_targets=listed_targets(R / "ops" / "price_targets.json", now))
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)
    return out


if __name__ == "__main__":
    if "--extract" in sys.argv:
        sys.path.insert(0, str(R / "ops"))
        import harness_check as hc
        rows = extract(fetch_forum(hc.get))
        print(f"extracted {len(rows)} posts: {Counter(r['src'] for r in rows)}", file=sys.stderr)
    o = write()
    print(json.dumps({k: v for k, v in o.items() if k != "rows"}, ensure_ascii=False))
    for r in o["rows"][:25]:
        print(r["target"], r["sku"], r["name"][:24], "|", r["why"])
