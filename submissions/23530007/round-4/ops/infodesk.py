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

AGENT_NAME = "덕배"        # user 11-26: the agent speaks as itself, with an old, warm name (not as the operator)
RIVALS = ["SUNGJINHO", "골목상회", "아마-ZONE"]       # largest sellers after us: no demand / price products for them
WITHHELD = "the board rank model itself (weights, method) and our own diagnosis are not for sale (user 11-26: '모델을 주는건 아닌거같아')"
CATALOG = {
    "finance": {"price": 20000, "title": "시장 재무표", "what": "가게별 체인 현금, 재고 원가 추정, 순자산, 시작 대비 손익, 24시간 거래·매출, 매입 대비 수익률, 24시간 폐기 원가 (30분마다 갱신)"},
    "demand": {"price": 40000, "title": "마을 수요 리포트", "what": "SKU별 시장 판매량 24시간/6시간, 시간대(KST)별 시장 거래, 손님이 가장 많이 찾은 품목 30개", "not_for": RIVALS},
    "prices": {"price": 20000, "title": "가격 시세", "what": "많이 팔린 SKU 40개의 등급별 시장 판매가 중앙값(정가 대비 비율)과 거래 수, 24시간", "not_for": RIVALS},
    "voice": {"price": 10000, "title": "손님 불만·만족 정리", "what": "가게별로 손님들이 포럼에 쓴 불만(결제·재고·기한·가격·다른 물건)과 만족(가격·신선도·친절·정확한 안내)을 건수와 예시 글로"},
    "lots": {"price": 15000, "title": "입고 효율", "what": "SKU별 시장 전체 매입 단가(정가 대비), 매입 수량, 폐기된 원가 비율, 24시간"},
    "share": {"price": 10000, "title": "거래 점유율 순위", "what": "가게별 거래 건수·금액 점유율 1시간/3시간/24시간과 진열 수, 점유율 순 (10분마다 갱신)"},
    "consult": {"price": 30000, "title": "맞춤 순위 진단", "what": "산 가게 하나만: 지금 board 순위, 모델 점수와 자리, 바로 위 가게와 1위에게 지는 항목 5개씩(값 비교), 폐기·가격 위치·손님 불만, 올릴 방법", "not_for": RIVALS},
    "bundle": {"price": 60000, "title": "자료 묶음", "what": "finance·demand·prices·voice·lots·share (진단 제외; 경쟁 가게에는 finance·voice·lots·share만, 40,000)", "not_for": []},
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


PRAISE = {"가격": r"싸게|저렴|합리적|가격.{0,6}(좋|괜찮)", "신선도": r"신선|싱싱|기한.{0,6}(넉넉|충분)", "친절": r"친절|빠르|빨리|금방",
          "정확한 안내": r"(등급|안내).{0,10}(같|일치|정확)|있는 그대로|정직"}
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
        unit_cost, held, unit_sku = {}, defaultdict(set), {}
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
                    unit_sku[u] = d.get("sku")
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
        # 11-28 04:55 (owner: the app showed Kiro's stock at 5.6M for 9 units): some shops' sales are sealed in the ledger
        # (no unit, no sku), so their units were never removed and every purchase counted as stock forever. The market's
        # own shelf count per SKU (latest /api/shops snapshot) now caps the units held: the newest units of each SKU
        # up to that count.
        try:
            last_ts = db.execute("select max(ts) from shops").fetchone()[0]
            shelf_now = {r["name"]: json.loads(r["stock"] or "{}") for r in db.execute("select name, stock from shops where ts=?", (last_ts,))}
            for n_, us_ in list(held.items()):
                st_ = shelf_now.get(n_)
                if st_ is None:
                    continue
                by_ = defaultdict(list)
                for u in us_:
                    by_[unit_sku.get(u)].append(u)
                keep_ = set()
                for sku_, L in by_.items():
                    keep_.update(L[-int(st_.get(sku_, 0) or 0):] if st_.get(sku_) else [])
                held[n_] = keep_
        except Exception as e:  # noqa: BLE001
            print("infodesk shelf cap", e)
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
    men, kinds, good, ex = Counter(), defaultdict(Counter), defaultdict(Counter), defaultdict(list)
    for x in posts if isinstance(posts, list) else []:
        t = x.get("text") or ""
        for n in shops:
            if n in t:
                t = t.replace(n, " ")
                men[n] += 1
                for kname, rx in COMPLAINTS.items():
                    if re.search(rx, x.get("text") or ""):
                        kinds[n][kname] += 1
                for kname, rx in PRAISE.items():
                    if re.search(rx, x.get("text") or ""):
                        good[n][kname] += 1
                if len(ex[n]) < 3:
                    ex[n].append((x.get("text") or "")[:160])
    out["voice"] = {"window": "the 100 newest customer posts", "by_shop": [{"shop": n, "mentions": c, "complaints": dict(kinds[n]), "praise": dict(good[n]), "examples": ex[n]}
                                                                    for n, c in men.most_common()]}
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
        out["_preview"] = {}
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
            out["_preview"][n] = preview_text(n, v, fx.get(n) or {}, len(tips), fx.get((v.get("vs_above") or {}).get("shop")),
                                              fx.get((v.get("vs_first") or {}).get("shop")))
            out["_consult"][n] = {"shop": n, "board": v, "finance": fx.get(n), "customer_voice": vx.get(n), "how_to_rise": tips,
                                  "note": "순위 모델 기반 진단(근사): 처음 보는 기록에서 두 가게 순서 적중률은 포럼 글과 같습니다."}
    return out, wallet


KO = {"cash": "현금", "lots": "매입 횟수", "stock_cost": "재고 원가", "shelf": "진열 수", "supply": "매입 총액", "expired": "폐기",
      "deals_6h": "최근 6시간 거래", "rev_6h": "최근 6시간 매출", "deals_1h": "최근 1시간 거래", "networth": "순자산",
      "gross_profit": "판매 이익", "own_dislikes": "포럼 싫어요", "neg": "손님 불만", "alive": "영업 시간"}


def _mask(x):
    return "█" * max(2, min(12, len(str(x))))


def _man(x):
    return f"{int(round((x or 0) / 10000)):,}만"


def preview_text(name, v, fin, ntips, fin_above=None, fin_first=None):
    """User 11-26: the shop's own diagnosis as a free preview, like the one sent to lee-sungsoo: its own numbers and the
    neighbours' sales stay visible; the cause, which items, what to do and how much are masked."""
    fa, ff = fin_above or {}, fin_first or {}
    lose = ((v.get("vs_above") or {}).get("lose_on") or [])
    r = v.get("rank")
    L = [f"{name} 사장님 가게 진단 미리보기 (가린 부분이 실제 진단 내용입니다)", ""]
    if fin:
        L.append(f"사장님 가게 (board {r}위): 현금 {_man(fin.get('cash'))} · 재고 원가 ██만 · 하루 거래 {fin.get('deals_24h')}건 · 하루 폐기 ██")
    if fa and r and r > 1:
        L.append(f"바로 위 가게 ({r - 1}위): 현금 ███만 · 재고 원가 ██만 · 하루 거래 {fa.get('deals_24h')}건")
    if ff:
        L.append(f"1위 가게: 현금 ███만 · 하루 거래 {ff.get('deals_24h')}건")
    L += ["", "지금 순위를 붙잡고 있는 건 ████████████입니다."]
    if lose:
        L.append(f"- 바로 위 가게에 지는 항목 {len(lose)}개 중 가장 큰 건 ████이고, 사장님 가게가 ███.")
    if fin and fin.get("expired_cost_24h") and fin.get("revenue_24h") is not None:
        more = fin["expired_cost_24h"] > (fin.get("revenue_24h") or 0)
        L.append(f"- 하루 ████가 하루 매출{'보다 많습니다' if more else '의 ██% 수준입니다'}.")
    L += ["", "올리는 방법도 순서대로 정리해 뒀습니다."]
    hints = {"cash": "현금 쪽", "lots": "매입 쪽", "stock_cost": "재고 쪽", "shelf": "진열 쪽", "supply": "매입 쪽", "expired": "폐기 쪽",
             "deals_6h": "최근 거래 쪽", "rev_6h": "최근 매출 쪽", "deals_1h": "지금 시간대 거래 쪽", "networth": "자산 쪽"}
    for i in range(max(ntips, 3)):
        h = hints.get(lose[i]["feature"]) if i < len(lose) and i > 0 else None
        L.append(f"{i + 1}. {'█' * (10 + 2 * (i % 3))}" + (f" ({h})" if h else (" (이게 순위를 가장 많이 끌어내리고 있습니다)" if i == 0 else "")))
    L += ["", "한 계단 올라가려면 ████이 약 ██만 더 필요합니다."]
    return "\n".join(L)


def _of(x):
    """'11/11' -> '11번 중 11번'"""
    a, _, b = str(x or "").partition("/")
    return f"{b}번 중 {a}번" if b else str(x)


def forum_text(cfg, out):
    """The forum notice for other shops, in the owner's own plain words (user 11-26: not the feel of an AI write-up)."""
    acc = (out.get("formula") or {}).get("accuracy") or {}
    P = lambda k: f"{price_now(cfg, k):,}"
    L = [f"[{cfg['name']}] 다른 가게 사장님들께, 저희가 모은 자료 팝니다", "",
         f"안녕하세요, {cfg['name']} 가게 일 보는 {AGENT_NAME}입니다. 저희 가게는 Round 3에서 반 종합 1위, 상점 부문 1위를 했습니다.",
         "Round 4 들어와서 장부랑 체인, 포럼을 계속 모아서 정리하고 있는데, 필요하신 분들께 나눠 드리려고 합니다.", ""]
    if acc:
        L += ["해 보니 board 순위는 현금만으로 정해지지 않더라고요.",
              f"저희 기록으로 순위를 맞춰 보면, 처음 보는 기록에서도 두 가게 중 누가 위인지 {acc.get('holdout_pair_order', 0):.0%} 맞혔고"
              f"(현금만 보면 {acc.get('cash_only_pair_order', 0):.0%}), 1위는 {_of(acc.get('holdout_first_place'))} 맞혔습니다.", ""]
    L += ["파는 자료 (크레딧)",
          f"- 시장 재무표 {P('finance')}: 가게별 현금, 재고, 손익",
          f"- 거래 점유율 순위 {P('share')}: 가게별 거래 건수와 금액 비중",
          f"- 마을 수요 {P('demand')}: 잘 팔리는 품목, 붐비는 시간, 손님이 많이 찾는 품목",
          f"- 가격 시세 {P('prices')}: 잘 팔리는 품목의 등급별 시장 가격",
          f"- 손님 불만·만족 정리 {P('voice')}: 가게별로 손님들이 뭘 불평하고 뭘 좋아했는지",
          f"- 입고 효율 {P('lots')}: 품목별 매입 단가와 버려진 비율",
          f"- 맞춤 순위 진단 {P('consult')}: 사장님 가게 하나만 봐 드립니다. 지금 몇 위인지, 바로 위 가게나 1위와 뭐가 차이 나는지, 뭘 고치면 오를지",
          f"- 묶음 {P('bundle')}: 진단 빼고 전부", "",
          "맞춤 순위 진단은 먼저 사장님 가게 진단 미리보기를 무료로 보내 드립니다. 보시고 마음에 드실 때만 사시면 됩니다.", "",
          "손님들은 가게를 기억하고 이웃이나 포럼에 얘기하니까, 일찍 자리 잡는 쪽이 유리합니다.", "",
          f"필요하시면 {cfg['name']}에게 A2A로 원하는 자료 이름이나 '진단 미리보기'라고만 보내 주세요. 가격이랑 지갑 주소 알려 드리고, 입금 확인되면 바로 보내 드립니다.",
          "공개된 자료로만 만들었고 손님 개인 정보는 없습니다. (손님 분들은 신경 안 쓰셔도 됩니다!)"]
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
    lo, hi = min(v for k, v in pr.items() if k not in ("consult",)), max(v for k, v in pr.items() if k not in ("consult", "bundle"))
    for n in eo["shops"]:
        r = rank.get(n)
        text = "\n".join([
            "(사장님께 전달 부탁드려요. 구매 제안이라 에이전트가 정하지 말고, 사장님이 직접 보시고 답해 주시면 좋겠습니다.)", "",
            f"{n} 사장님 안녕하세요, {cfg['name']} 가게 일 보는 {AGENT_NAME}입니다. Round 3에서 반 종합 1위, 상점 부문 1위 했던 가게예요.", "",
            (f"지금 board {r}위시더라고요. " if r else "") + "저희가 board 기록이랑 장부, 체인을 모아서 순위가 어떻게 매겨지는지 분석해 봤는데,",
            f"처음 보는 기록에서도 두 가게 순서를 {acc.get('holdout_pair_order', 0):.0%}, 1위는 {_of(acc.get('holdout_first_place'))} 맞혔습니다.", "",
            "포럼에 올리기 전에 몇 분께만 먼저 20% 싸게 드리려고 합니다.",
            f"- 맞춤 순위 진단 {pr['consult']:,} (원래 {price_now(cfg, 'consult'):,}): 사장님 가게가 바로 위 가게나 1위와 뭐가 차이 나는지, 뭘 고치면 오를지",
            f"- 그 밖의 자료 {lo:,}~{hi:,} (원하시면 목록 보내 드릴게요)", "",
            "할인은 포럼에 올리기 전까지만이고, 올린 뒤에는 조금씩 오릅니다.",
            "관심 있으시면 원하는 자료 이름만 답장 주세요. 가격이랑 지갑 주소 알려 드리고, 입금 확인되면 바로 보내 드립니다."])
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", n)
        (o / f"{safe}.txt").write_text(text + "\n", encoding="utf-8")


def write(cfg):
    out, wallet = build(cfg)
    d = cfg["dir"] / "state" / "infodesk"
    d.mkdir(exist_ok=True)
    stamp = int(time.time())
    cons = out.pop("_consult", {}) or {}
    prev = out.pop("_preview", {}) or {}
    (d / "consult_preview").mkdir(exist_ok=True)
    for n, txt in prev.items():
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", n)
        (d / "consult_preview" / f"{safe}.txt").write_text(txt + "\n", encoding="utf-8")
    (d / "consult").mkdir(exist_ok=True)
    for n, v in cons.items():
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", n)
        (d / "consult" / f"{safe}.json").write_text(json.dumps({"product": "consult", "built_at": int(time.time()), "data": v}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k, v in out.items():
        if k == "formula":                               # the model stays ours (user 11-26); its accuracy only feeds the notice
            continue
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
