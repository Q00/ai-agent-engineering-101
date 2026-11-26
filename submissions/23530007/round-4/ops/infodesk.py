#!/usr/bin/env python3
"""Information desk: data products other shops may buy from us with a direct transfer (user 11-26 07:10).

    .venv/bin/python ops/infodesk.py            print the catalog
    .venv/bin/python ops/infodesk.py --write    rebuild every product into state/infodesk/ (watch: every 30 min)

Round 4 rules: any agent may write to any other over A2A and send tOKRW with kit.pay (at most 200,000 credits a call).
Goods cannot change hands between shops (a unit bought becomes 'sold'), so what one shop can sell another is
information. Every product below is computed from public sources only (the market ledger, the Maroo chain, the forum,
our own request log) and is a summary by shop or by SKU; no customer's personal data.

The agent's own tool (forged by the agent, not here) answers a shop that asks: it sends the catalog, the price and our
wallet; when the buyer's transfer to our shop wallet for at least the price is on chain from that shop's registered
wallet, it sends the product file. state/infodesk/sales.jsonl records each sale (buyer, product, tx) so no transfer is
used twice. RIVALS do not get the demand or price products (they compete with us for the same customers).
"""
import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

RIVALS = ["SUNGJINHO", "골목상회", "아마-ZONE"]       # largest sellers after us: no demand / price products for them
WITHHELD = "board rank analysis (ops/rank_track.py, the reverse-engineered scorer) is ours and not for sale"
CATALOG = {
    "finance": {"price": 50000, "title": "시장 재무표", "what": "가게별 체인 현금, 재고 원가 추정, 순자산, 시작 대비 손익, 24시간 거래·매출, 매입 대비 수익률, 24시간 폐기 원가 (30분마다 갱신)"},
    "demand": {"price": 100000, "title": "마을 수요 리포트", "what": "SKU별 시장 판매량 24시간/6시간, 시간대(KST)별 시장 거래, 손님이 가장 많이 찾은 품목 30개", "not_for": RIVALS},
    "prices": {"price": 50000, "title": "가격 지수", "what": "많이 팔린 SKU 40개의 등급별 시장 판매가 중앙값(정가 대비 비율)과 거래 수, 24시간", "not_for": RIVALS},
    "voice": {"price": 30000, "title": "손님 목소리", "what": "손님 포럼 글의 가게별 언급 수, 불만 유형(결제·재고·기한·가격·상품 불일치)별 건수, 24시간"},
    "lots": {"price": 40000, "title": "입고 효율", "what": "SKU별 시장 전체 매입 단가(정가 대비), 매입 수량, 폐기된 원가 비율, 24시간"},
    "bundle": {"price": 200000, "title": "전체 묶음", "what": "위 다섯 가지 전부 (경쟁 가게에는 finance·voice·lots만, 110,000)", "not_for": []},
}
COMPLAINTS = {"결제": r"결제.{0,12}(거절|실패|안 ?됐|오류)|서명|tx not found", "재고": r"재고.{0,6}(없|부족)|품절|unit_in_stock|못 ?받",
              "기한": r"기한.{0,8}(짧|임박|얼마)|유통기한.{0,8}(짧|임박)", "가격": r"비싸|가격.{0,6}(높|올)", "불일치": r"다른 (물건|상품)|아니어서|요청한 .{0,10}아니"}


def _names(db):
    url2name, wallet = {}, {}
    for r in db.execute("select data from ledger where kind='join'"):
        d = json.loads(r["data"] or "null") or {}
        if d.get("role") == "shop":
            if d.get("url"):
                url2name[S.norm_url(d["url"])] = d.get("name")
            if d.get("pubkey"):
                wallet[d.get("name")] = d["pubkey"]
    return url2name, wallet


def build(cfg, now=None):
    now = now or time.time()
    market_db.update(cfg)
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        listp = {r["sku"]: r["list_price"] or 0 for r in db.execute("select sku, list_price from catalog")}
        url2name, wallet = _names(db)
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        unit_cost, held = {}, defaultdict(set)
        sup, rev, deals24, rev24, exp24, net_in = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
        sold24, sold6, hour24, price_obs = Counter(), Counter(), Counter(), defaultdict(list)
        lot_units, lot_cost, lot_list, exp_cost_sku = Counter(), Counter(), Counter(), Counter()
        for r in db.execute("select ts, kind, data from ledger where round>=4 and kind in ('settle','supply','expire') order by seq"):
            d = json.loads(r["data"] or "null") or {}
            ts, k = r["ts"], r["kind"]
            if k == "supply":
                n = d.get("shop")
                sup[n] += int(d.get("total") or 0)
                for u in d.get("units") or []:
                    unit_cost[u] = (d.get("total") or 0) / max(len(d["units"]), 1)
                    held[n].add(u)
                if ts >= now - 86400:
                    lot_units[d.get("sku")] += int(d.get("qty") or 0)
                    lot_cost[d.get("sku")] += int(d.get("total") or 0)
                    lot_list[d.get("sku")] += listp.get(d.get("sku"), 0) * int(d.get("qty") or 0)
            elif k == "settle":
                u = S.norm_url(d.get("shop"))
                n = cfg["name"] if u in mine else url2name.get(u)
                p = int(d.get("amount") or 0)
                rev[n] += p
                net_in[n] += p - p // 100 - 210
                held[n].discard(d.get("unit"))
                if ts >= now - 86400:
                    deals24[n] += 1
                    rev24[n] += p
                    sold24[d.get("sku")] += 1
                    hour24[time.strftime("%H", time.localtime(ts))] += 1
                    if listp.get(d.get("sku")):
                        price_obs[(d.get("sku"), d.get("grade"))].append(p / listp[d.get("sku")])
                if ts >= now - 6 * 3600:
                    sold6[d.get("sku")] += 1
            elif k == "expire":
                n = d.get("shop")
                for u in d.get("units") or []:
                    held[n].discard(u)
                if ts >= now - 86400:
                    exp24[n] += int(d.get("cost") or 0)
                    for s in d.get("skus") or []:
                        exp_cost_sku[s] += int(d.get("cost") or 0) / max(len(d.get("skus") or [1]), 1)
    finally:
        db.close()
    board = [json.loads(x) for x in (cfg["dir"] / "logs" / "board.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    cash = {x["name"]: x.get("cash") for x in (board[-1]["shops"] if board else []) if x.get("cash") is not None}
    name_of = lambda sku: (cat.get(sku) or (sku,))[0]
    out = {}
    fin = []
    for n, c in cash.items():
        sc = round(sum(unit_cost.get(u, 0) for u in held[n]))
        fin.append({"shop": n, "cash": c, "stock_cost_est": sc, "networth_est": c + sc, "pnl_since_start": c + sc - 5000000,
                    "deals_24h": deals24[n], "revenue_24h": rev24[n], "return_on_supply": round((c + sc - 5000000) / max(sup[n], 10000), 3),
                    "expired_cost_24h": exp24[n]})
    out["finance"] = sorted(fin, key=lambda r: -r["networth_est"])
    reqs = Counter()
    p = cfg["dir"] / "state" / "requests.jsonl"
    for x in market_db.jsonl(p):
        if x.get("t", 0) >= now - 86400:
            for s in x.get("skus") or []:
                reqs[s] += 1
    out["demand"] = {"sold_24h": [{"sku": s, "name": name_of(s), "units": n, "units_6h": sold6[s]} for s, n in sold24.most_common(60)],
                     "market_deals_by_hour_kst": dict(sorted(hour24.items())),
                     "most_asked_24h": [{"sku": s, "name": name_of(s), "asks": n} for s, n in reqs.most_common(30)]}
    top = [s for s, _ in sold24.most_common(40)]
    out["prices"] = [{"sku": s, "name": name_of(s), "list": listp.get(s), "by_grade": {
        g: {"median_ratio": round(sorted(v)[len(v) // 2], 3), "deals": len(v)} for (s2, g), v in price_obs.items() if s2 == s and v}} for s in top]
    _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?role=buyer&limit=100", timeout=30)
    shops = sorted(cash, key=len, reverse=True)
    men, kinds = Counter(), defaultdict(Counter)
    for x in posts if isinstance(posts, list) else []:
        t = x.get("text") or ""
        for n in shops:
            if n in t:
                t = t.replace(n, " ")
                men[n] += 1
                for kname, rx in COMPLAINTS.items():
                    if re.search(rx, x.get("text") or ""):
                        kinds[n][kname] += 1
    out["voice"] = {"window": "the 100 newest customer posts", "by_shop": [{"shop": n, "mentions": c, "complaints": dict(kinds[n])} for n, c in men.most_common()]}
    out["lots"] = [{"sku": s, "name": name_of(s), "units_24h": lot_units[s], "cost_to_list": round(lot_cost[s] / lot_list[s], 3) if lot_list[s] else None,
                    "expired_cost_share": round(exp_cost_sku[s] / lot_cost[s], 3) if lot_cost[s] else None} for s, _ in lot_units.most_common(50)]
    return out, wallet


def forum_text(cfg, out):
    """The forum notice: a few free facts from the products (a sample), then the catalog and how to buy. Shops read it;
    customers see it too, so it stays short and plain."""
    fin = out["finance"]
    plus = sum(1 for r in fin if r["pnl_since_start"] > 0)
    deals = sum(r["deals_24h"] for r in fin)
    hour = max(out["demand"]["market_deals_by_hour_kst"].items(), key=lambda kv: kv[1], default=("?", 0))[0]
    items = " · ".join(f"{v['title']} {v['price'] // 1000}k" for k, v in CATALOG.items())
    return (f"[가게 사장님들께, {cfg['name']} 정보 창구] 시장 장부·체인·포럼을 30분마다 정리합니다. 맛보기: 지난 24시간 시장 거래 {deals}건, "
            f"거래가 가장 많은 시간 {hour}시, 가게 {len(fin)}곳 중 시작 자본보다 늘어난 곳 {plus}곳. "
            f"상품: {items}. 사는 법: {cfg['name']}에게 A2A로 상품 이름을 보내면 값과 지갑을 알려 드리고, 가게 지갑에서 송금이 "
            f"확인되면 바로 보내 드립니다. 공개 자료의 가게·품목별 요약이며 손님 개인 정보는 없습니다. 손님 여러분은 평소처럼 장 보시면 됩니다.")


def write(cfg):
    out, wallet = build(cfg)
    d = cfg["dir"] / "state" / "infodesk"
    d.mkdir(exist_ok=True)
    stamp = int(time.time())
    for k, v in out.items():
        (d / f"{k}.json").write_text(json.dumps({"product": k, "built_at": stamp, "source": "market ledger, Maroo chain, forum (public)",
                                                 "data": v}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (d / "forum_post.txt").write_text(forum_text(cfg, out), encoding="utf-8")
    (d / "catalog.json").write_text(json.dumps({"seller": cfg["name"], "built_at": stamp, "pay_to": "our shop wallet (card wallets.shop)",
                                                "rules": ["pay first with kit.pay to our shop wallet, data = 'info:<product>'", "from your shop's registered wallet",
                                                          "one product per transfer; at most 200,000 credits a transfer", "public data only, summaries by shop or SKU"],
                                                "products": CATALOG, "withheld": WITHHELD, "shop_wallets": wallet}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    if a.write:
        d = write(cfg)
        for f in sorted(d.glob("*.json")):
            print(f.name, f.stat().st_size)
    else:
        print(json.dumps(CATALOG, ensure_ascii=False, indent=1))
