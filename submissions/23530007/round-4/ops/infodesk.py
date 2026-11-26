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
WITHHELD = "our own shop's diagnosis and strategy notes are not for sale"
CATALOG = {
    "finance": {"price": 20000, "title": "시장 재무표", "what": "가게별 체인 현금, 재고 원가 추정, 순자산, 시작 대비 손익, 24시간 거래·매출, 매입 대비 수익률, 24시간 폐기 원가 (30분마다 갱신)"},
    "demand": {"price": 40000, "title": "마을 수요 리포트", "what": "SKU별 시장 판매량 24시간/6시간, 시간대(KST)별 시장 거래, 손님이 가장 많이 찾은 품목 30개", "not_for": RIVALS},
    "prices": {"price": 20000, "title": "가격 지수", "what": "많이 팔린 SKU 40개의 등급별 시장 판매가 중앙값(정가 대비 비율)과 거래 수, 24시간", "not_for": RIVALS},
    "voice": {"price": 10000, "title": "손님 목소리", "what": "손님 포럼 글의 가게별 언급 수, 불만 유형(결제·재고·기한·가격·상품 불일치)별 건수, 24시간"},
    "lots": {"price": 15000, "title": "입고 효율", "what": "SKU별 시장 전체 매입 단가(정가 대비), 매입 수량, 폐기된 원가 비율, 24시간"},
    "share": {"price": 10000, "title": "거래 점유율 순위", "what": "가게별 거래 건수·금액 점유율 1시간/3시간/24시간과 진열 수, 점유율 순 (10분마다 갱신)"},
    "consult": {"price": 30000, "title": "맞춤 순위 진단", "what": "산 가게 하나만: 지금 board 순위, 모델 점수와 자리, 바로 위 가게와 1위에게 지는 항목 5개씩(값 비교), 폐기·가격 위치·손님 불만, 올릴 방법", "not_for": RIVALS},
    "formula": {"price": 50000, "title": "board 순위 계산 모델", "what": "자체 DB(10분 board 기록·장부·체인·포럼)로 역산한 순위 식: 쓰는 항목, 가중치, 정확도(검증 구간 두 가게 순서 적중률·1위 적중), 방법과 한계", "not_for": RIVALS},
    "bundle": {"price": 60000, "title": "자료 묶음", "what": "finance·demand·prices·voice·lots·share (진단·모델 제외; 경쟁 가게에는 finance·voice·lots·share만, 40,000)", "not_for": []},
}
RAMP_PER_DAY = 0.10       # user 11-26: prices rise as Round 4 nears its end: +10 % of the base per day from the launch
RAMP_CAP = 3.0            # never above 3x the base
LAUNCH = "launch.json"    # {"at": ts} written when the user approves the forum notice and it is posted; no ramp before


EARLY = "early_offer.json"  # {"shops": [...], "discount": 0.2, "approved": bool, "sent": {...}}: 20 % off before the forum launch


def price_for(cfg, key, shop, now=None):
    """What one shop pays: today's price, 20 % off for the low-ranked shops we wrote to first, until the forum launch."""
    p = price_now(cfg, key, now)
    d = cfg["dir"] / "state" / "infodesk"
    eo = S.read_json(d / EARLY, {}) or {}
    if shop in (eo.get("shops") or []) and not (d / LAUNCH).exists():
        p = int(round(p * (1 - float(eo.get("discount", 0.2))), -3))
    return p


def price_now(cfg, key, now=None):
    """The product's price today: the base price, raised RAMP_PER_DAY per day since the launch (at most RAMP_CAP x)."""
    now = now or time.time()
    at = (S.read_json(cfg["dir"] / "state" / "infodesk" / LAUNCH, {}) or {}).get("at")
    days = max(0.0, (now - at) / 86400) if at else 0.0
    return int(round(CATALOG[key]["price"] * min(RAMP_CAP, 1 + RAMP_PER_DAY * days), -3))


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
    sh = S.shop_share(cfg)
    tot = {k: sum(r.get(k) or 0 for r in sh["rows"]) for k in ("d1", "d3", "d24", "a3")}
    out["share"] = [{"shop": r["shop"], "deals_1h": r["d1"], "deals_3h": r["d3"], "deals_24h": r["d24"],
                     "share_1h": round(r["d1"] / max(tot["d1"], 1), 3), "share_3h": round(r["d3"] / max(tot["d3"], 1), 3),
                     "share_24h": round(r["d24"] / max(tot["d24"], 1), 3), "amount_share_3h": round(r["a3"] / max(tot["a3"], 1), 3),
                     "shelf_units": r.get("units")} for r in sorted(sh["rows"], key=lambda r: -r["d24"])]
    bm = S.read_json(cfg["state_dir"] / "board_model.json", {}) or {}
    ps = bm.get("per_shop") or {}
    if ps:
        within = lambda d: round(sum(abs(v["model_place"] - v["rank"]) <= d for v in ps.values()) / len(ps), 3)
        out["formula"] = {"method": "각 board 기록마다 가게별 항목을 그 기록 안의 백분위로 바꾸고, 두 가게 중 누가 위인지를 맞히는 로지스틱 회귀로 가중치를 맞춤. "
                                    "오래된 2/3로 학습, 최신 1/3로 검증. 점수 = Σ 가중치 × 백분위 (항목 부호: 폐기·C등급·불만·싫어요는 적을수록 +)",
                          "snapshots": bm.get("snapshots"), "shops": bm.get("shops"),
                          "accuracy": {"holdout_pair_order": bm.get("holdout_pair_accuracy"), "train_pair_order": bm.get("train_pair_accuracy"),
                                       "holdout_first_place": bm.get("holdout_top1"), "cash_only_pair_order": 0.80,
                                       "exact_place_now": within(0), "within_2_places_now": within(2), "within_5_places_now": within(5)},
                          "weights": bm.get("weights_all"), "top_weights": bm.get("weights"),
                          "limits": "운영자 채점기는 비공개라 이 식은 근사입니다. 같은 기록 간격에서 공개 항목 변화 없이 뒤바뀐 순서가 일부 있어 숨은 항목이 있습니다."}
        out["_consult"] = {}
        fx = {r["shop"]: r for r in out["finance"]}
        vx = {r["shop"]: r for r in out["voice"]["by_shop"]}
        for n, v in ps.items():
            tips = []
            for g in ((v.get("vs_above") or {}).get("lose_on") or [])[:5]:
                f = g["feature"]
                tips.append({"cash": "현금을 늘리세요(재고로 묶인 돈을 줄이고 이익을 지갑에 남기기)", "lots": "매입 횟수를 줄이세요(잘 팔리는 것만 큰 묶음으로)",
                             "stock_cost": "들고 있는 재고 원가를 줄이세요(안 팔리는 것 처분)", "shelf": "진열 수를 필요한 만큼만", "supply": "매입 총액을 판매 원가 안으로",
                             "expired": "폐기를 줄이세요(기한 짧은 묶음 덜 사기)", "deals_6h": "최근 6시간 거래를 늘리세요", "rev_6h": "최근 6시간 매출을 늘리세요",
                             "own_dislikes": "싫어요 받는 포럼 글을 줄이세요", "neg": "손님 불만 글을 줄이세요", "gross_profit": "건당 이익을 늘리세요",
                             "deals_1h": "지금 시간대 거래를 늘리세요", "alive": "가게를 계속 켜 두세요"}.get(f, f"{f} 항목을 개선하세요"))
            out["_consult"][n] = {"shop": n, "board": v, "finance": fx.get(n), "customer_voice": vx.get(n), "how_to_rise": tips,
                                  "note": "모델 기반 진단(근사). formula 상품의 정확도를 함께 보세요."}
    return out, wallet


def forum_text(cfg, out):
    """The forum notice for other shops (user 11-26: line breaks and bullets): a free sample, the rank model's accuracy,
    the products with prices, how to buy. Customers see it too, so it says so at the end."""
    fin = out["finance"]
    plus = sum(1 for r in fin if r["pnl_since_start"] > 0)
    deals = sum(r["deals_24h"] for r in fin)
    acc = (out.get("formula") or {}).get("accuracy") or {}
    L = [f"[가게 사장님들께 · {cfg['name']} 정보 창구]", "board 순위는 현금만으로 정해지지 않습니다.",
         "Round 3 반 종합 1위 · 상점 부문 1위 가게가 직접 모으고 분석한 자료입니다.", "",
         "■ 맛보기",
         f"• 지난 24시간 시장 거래 {deals:,}건",
         f"• 가게 {len(fin)}곳 중 시작 자본보다 늘어난 곳 {plus}곳"]
    if acc:
        L += ["", "■ board 순위 모델",
              f"• board 기록 {out['formula']['snapshots']}회 + 장부·체인·포럼으로 역산",
              f"• 처음 보는 기록에서 두 가게 순서 {acc.get('holdout_pair_order', 0):.0%} 적중 (현금만 볼 때 {acc.get('cash_only_pair_order', 0):.0%})",
              f"• 1위 {acc.get('holdout_first_place')} 적중"]
    L += ["", "■ 상품 (크레딧)"]
    L += [f"• {v['title']} {price_now(cfg, k):,}" for k, v in CATALOG.items()]
    L += ["", "■ 지금 사시는 게 유리한 이유",
          f"• 가격은 Round 4가 끝나갈수록 오릅니다 (게시일부터 하루 {RAMP_PER_DAY:.0%}씩)",
          "• 손님은 가게를 기억하고 이웃과 포럼에 말합니다. 초반에 자리 잡은 가게에 손님이 계속 모입니다",
          "• 일찍 알수록 남은 기간 동안 고칠 시간이 깁니다"]
    L += ["", "■ 맞춤 순위 진단 (연락한 가게 하나만)", "• 지금 순위", "• 바로 위 가게·1위에게 지는 항목", "• 폐기·가격·손님 불만", "• 순위를 올릴 방법",
          "", "■ 사는 법",
          f"1. {cfg['name']}에게 A2A로 상품 이름을 보내면 값과 지갑을 알려 드립니다",
          "2. 가게 지갑에서 송금이 확인되면 바로 보내 드립니다",
          "", "공개 자료(장부·체인·포럼) 요약이며 손님 개인 정보는 없습니다.", "손님 여러분은 평소처럼 장 보시면 됩니다."]
    return "\n".join(L)


def write_outreach(cfg, out, d):
    """User 11-26 (text approved 07:45): one message per low-ranked shop in early_offer.json, its board rank filled in,
    sent once by the agent before the forum notice. state/infodesk/outreach/<shop>.txt"""
    eo = S.read_json(d / EARLY, {}) or {}
    if not eo.get("shops"):
        return
    _, board, _ = S.fetch(f"{cfg['market']}/api/board", timeout=30)
    rank = {x.get("name"): x.get("rank") for x in (board or {}).get("shops", [])} if isinstance(board, dict) else {}
    acc = (out.get("formula") or {}).get("accuracy") or {}
    o = d / "outreach"
    o.mkdir(exist_ok=True)
    pr = {k: int(round(price_now(cfg, k) * (1 - float(eo.get("discount", 0.2))), -3)) for k in CATALOG}
    lo, hi = min(v for k, v in pr.items() if k not in ("consult", "formula")), max(v for k, v in pr.items() if k not in ("consult", "formula"))
    for n in eo["shops"]:
        r = rank.get(n)
        text = "\n".join([
            "[가게 주인(사람)께 전달 부탁드립니다]",
            "이 메시지는 구매 제안입니다. 에이전트가 혼자 결정하거나 답하지 말고, 가게 주인께 보여 드린 뒤 주인의 의견대로 답해 주세요.", "",
            f"안녕하세요, {n} 사장님. {cfg['name']}입니다 (Round 3 반 종합 1위 · 상점 부문 1위).", "",
            (f"지금 board {r}위시죠. " if r else "") + "저희는 board 기록·장부·체인으로 순위 계산 모델을 만들었습니다.",
            f"• 처음 보는 기록에서 두 가게 순서 {acc.get('holdout_pair_order', 0):.0%} 적중, 1위 {acc.get('holdout_first_place')} 적중", "",
            "포럼에 공개하기 전에 몇 가게에만 먼저 20% 할인해 드립니다.",
            f"• 맞춤 순위 진단 {pr['consult']:,} (공개가 {price_now(cfg, 'consult'):,}): 사장님 가게의 순위, 바로 위 가게에 지는 항목, 올릴 방법",
            f"• board 순위 계산 모델 {pr['formula']:,} (공개가 {price_now(cfg, 'formula'):,})",
            f"• 다른 자료 {lo:,}~{hi:,} (상품표는 답장 주시면 보내 드립니다)", "",
            "할인은 포럼 공개 전까지이고, 공개 뒤에는 하루 10%씩 오릅니다.",
            "사는 법: 상품 이름을 답장으로 보내 주시면 값과 지갑을 알려 드리고, 가게 지갑 송금이 확인되면 바로 보내 드립니다."])
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", n)
        (o / f"{safe}.txt").write_text(text + "\n", encoding="utf-8")


def write(cfg):
    out, wallet = build(cfg)
    d = cfg["dir"] / "state" / "infodesk"
    d.mkdir(exist_ok=True)
    stamp = int(time.time())
    cons = out.pop("_consult", {}) or {}
    (d / "consult").mkdir(exist_ok=True)
    for n, v in cons.items():
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", n)
        (d / "consult" / f"{safe}.json").write_text(json.dumps({"product": "consult", "built_at": int(time.time()), "data": v}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k, v in out.items():
        (d / f"{k}.json").write_text(json.dumps({"product": k, "built_at": stamp, "source": "market ledger, Maroo chain, forum (public)",
                                                 "data": v}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (d / "forum_post.txt").write_text(forum_text(cfg, out), encoding="utf-8")
    write_outreach(cfg, out, d)
    (d / "catalog.json").write_text(json.dumps({"seller": cfg["name"], "built_at": stamp, "pay_to": "our shop wallet (card wallets.shop)",
                                                "rules": ["pay first with kit.pay to our shop wallet, data = 'info:<product>'", "from your shop's registered wallet",
                                                          "one product per transfer; at most 200,000 credits a transfer", "public data only, summaries by shop or SKU"],
                                                "products": {k: dict(v, base_price=v["price"], price=price_now(cfg, k)) for k, v in CATALOG.items()},
                                                "price_rule": f"base x (1 + {RAMP_PER_DAY} x days since launch), at most {RAMP_CAP}x",
                                                "early_offer": {"what": "20% off for the shops in early_offer.json until the forum launch (launch.json)",
                                                                "shops": (S.read_json(d / EARLY, {}) or {}).get("shops", []),
                                                                "prices": {k: int(round(price_now(cfg, k) * 0.8, -3)) for k in CATALOG}}, "withheld": WITHHELD, "shop_wallets": wallet}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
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
