#!/usr/bin/env python3
"""Info desk menu reports, each tailored to the shop that buys it (user 11-26: "모든 메뉴에 대해 템플릿").

    .venv/bin/python ops/menu_report.py <menu> "<shop>" [--full]
    .venv/bin/python ops/menu_report.py all "<shop>" [--full]        every menu (samples)

menus: demand prices lots share voice finance bundle   (consult = ops/consult_report.py)

Every report: the buyer's own numbers in the open; a "today" list of actions with credits per day first; in the
preview only the first row of each table and the first action stay visible, the rest is masked. Public data only
(market ledger, chain, forum) plus our own request log for "asked for and nobody had it"; no customer is named.
Files: state/infodesk/reports/<shop>_<menu>_<preview|full>_<KST time>.{md,pdf}, a copy of the PDF in app/reports.
"""
import argparse
import json
import re
import statistics as st
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402
from consult_report import M, won, to_md, to_tex, facts, narrate, with_narration  # noqa: E402

TITLES = {"demand": "마을 수요 리포트", "prices": "가격 시세", "lots": "입고 효율", "share": "거래 점유율 순위",
          "voice": "손님 불만·만족 정리", "finance": "시장 재무표", "bundle": "자료 묶음"}


class Data:
    """One pass over the ledger for the last 48 h; everything the menus need."""

    def __init__(self, cfg, now=None):
        self.cfg, self.now = cfg, now or time.time()
        db = market_db.connect(cfg)
        try:
            self.cat = {r["sku"]: {"name": r["name"], "list": r["list_price"] or 0, "hours": r["shelf_hours"], "kind": r["kind"]}
                        for r in db.execute("select sku, name, list_price, shelf_hours, kind from catalog")}
            url = {}
            for r in db.execute("select data from ledger where kind='join'"):
                d = json.loads(r["data"] or "null") or {}
                if d.get("role") == "shop" and d.get("url"):
                    url[S.norm_url(d["url"])] = d.get("name")
            mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
            self.sales, self.supply, self.expire = [], [], []
            for r in db.execute("select ts, kind, data from ledger where round>=4 and kind in ('settle','supply','expire') and ts>=? order by seq",
                                (self.now - 48 * 3600,)):
                d = json.loads(r["data"] or "null") or {}
                if r["kind"] == "settle":
                    if not d.get("amount"):
                        continue
                    u = S.norm_url(d.get("shop"))
                    self.sales.append((r["ts"], cfg["name"] if u in mine else url.get(u), d.get("buyer"), d.get("sku"), int(d["amount"]), d.get("grade")))
                elif r["kind"] == "supply":
                    self.supply.append((r["ts"], d.get("shop"), d.get("sku"), int(d.get("qty") or 0), int(d.get("total") or 0)))
                else:
                    for s_ in d.get("skus") or []:
                        self.expire.append((r["ts"], d.get("shop"), s_, (d.get("cost") or 0) / max(len(d["skus"]), 1)))
        finally:
            db.close()
        self.fin = {r.get("shop"): r for r in (S.read_json(cfg["dir"] / "state" / "infodesk" / "finance.json", {}) or {}).get("data", [])}
        self.voice = {r.get("shop"): r for r in ((S.read_json(cfg["dir"] / "state" / "infodesk" / "voice.json", {}) or {}).get("data") or {}).get("by_shop", [])}

    def nm(self, s_, n=26):
        return (self.cat.get(s_) or {}).get("name", s_ or "?")[:n]

    def ratio(self, s_, amount):
        return amount / ((self.cat.get(s_) or {}).get("list") or 1)

    def day(self, ago=0):
        a, b = self.now - (ago + 1) * 86400, self.now - ago * 86400
        return [x for x in self.sales if a <= x[0] < b]


def rows_first(rows, full):
    return [r if (full or i == 0) else [M] * len(r) for i, r in enumerate(rows)]


def todo_block(items, full):
    return ("ol", [t if (full or i == 0) else M for i, t in enumerate(items)])


def head(D, shop, menu, full):
    f = D.fin.get(shop) or {}
    return [("h1", f"{shop} · {TITLES[menu]} {'' if full else '(샘플)'}".strip()),
            ("p", f"yms979 가게 일 보는 덕배 · {time.strftime('%Y-%m-%d %H:%M', time.gmtime(D.now + 9 * 3600))} KST · 최근 24시간 기준"
                  + ("" if full else " · 가린 부분이 실제 내용입니다")),
            ("p", f"사장님 가게: 하루 거래 {f.get('deals_24h', '—')}건 · 매출 {won(f.get('revenue_24h'))} · 현금 {won(f.get('cash'))} · 재고 원가 {won(f.get('stock_cost_est'))}")]


def demand(D, shop, full):
    t, y = Counter(x[3] for x in D.day(0)), Counter(x[3] for x in D.day(1))
    mine = Counter(x[3] for x in D.day(0) if x[1] == shop)
    hours = Counter(time.gmtime(x[0] + 9 * 3600).tm_hour for x in D.day(0))
    asks = Counter()
    for r in market_db.jsonl(D.cfg["dir"] / "state" / "requests.jsonl")[-6000:]:
        if r.get("t", 0) >= D.now - 86400:
            for s_ in set(r.get("skus") or []):
                asks[s_] += 1
    held_any = set()
    _, sh, _ = S.fetch(f"{D.cfg['market']}/api/shops", timeout=20)
    for x in (sh or {}).get("shops", []) if isinstance(sh, dict) else []:
        held_any |= {k for k, v in (x.get("stock") or {}).items() if v}
    unmet = [(s_, n) for s_, n in asks.most_common(40) if s_ not in held_any][:8]
    lack = [(s_, n) for s_, n in t.most_common(40) if not mine.get(s_) and n >= 5][:8]
    rows = [[D.nm(s_), f"{n}", f"{n - y.get(s_, 0):+d}", f"{mine.get(s_, 0)}"] for s_, n in t.most_common(12)]
    B = head(D, shop, "demand", full)
    B += [("h2", "1. 오늘 할 일"), todo_block([
        f"시장에서 가장 많이 팔리는 '{D.nm(t.most_common(1)[0][0], 18)}' 하루 {t.most_common(1)[0][1]}개: 사장님 가게는 {mine.get(t.most_common(1)[0][0], 0)}개" if t else "—",
        f"잘 팔리는데 사장님 가게에서 안 팔린 품목 {len(lack)}개 들이기 (아래 3번)",
        f"손님이 찾았는데 시장 어디에도 없던 품목 {len(unmet)}개: 먼저 들이면 경쟁 없이 팝니다 (아래 4번)",
        f"손님이 가장 많은 시간 {', '.join(f'{h}시' for h, _ in hours.most_common(3))} 전에 재고 채우기"], full)]
    B += [("h2", "2. 많이 팔리는 품목 (시장 하루 판매, 어제 대비, 사장님 판매)"), ("table", [["품목", "시장", "어제 대비", "사장님"]] + rows_first(rows, full))]
    B += [("h2", "3. 잘 팔리는데 사장님 가게에서 안 팔린 품목"),
          ("table", [["품목", "시장 하루 판매", "추천 들일 수량(하루)"]] + rows_first([[D.nm(s_), f"{n}", f"{max(1, round(n * 0.1))}"] for s_, n in lack], full))]
    B += [("h2", "4. 손님이 찾았는데 시장 어디에도 없던 품목 (독점 정보)"),
          ("table", [["품목", "24시간 문의 수"]] + rows_first([[D.nm(s_), f"{n}"] for s_, n in unmet] or [["해당 없음", "—"]], full))]
    B += [("h2", "5. 시간대별 시장 거래 (KST)"), ("p", " · ".join(f"{h}시 {n}" for h, n in sorted(hours.items())) if full else
                                                 f"가장 많은 시간 {hours.most_common(1)[0][0]}시 · 나머지 시간표는 전체판에")]
    return B


def prices(D, shop, full):
    mk, mine, low = defaultdict(list), defaultdict(list), {}
    for ts, w, b, s_, a, g in D.day(0):
        r = D.ratio(s_, a)
        mk[(s_, g)].append(r)
        if w == shop:
            mine[(s_, g)].append(r)
        if (s_, g) not in low or r < low[(s_, g)][0]:
            low[(s_, g)] = (r, w)
    top = sorted(mk, key=lambda k: -len(mk[k]))[:12]
    rows = [[f"{D.nm(k[0], 20)} {k[1] or ''}", f"{st.median(mk[k]):.0%}", f"{low[k][0]:.0%}", f"{st.median(mine[k]):.0%}" if mine.get(k) else "—", f"{len(mk[k])}"] for k in top]
    our_offers = market_db.jsonl(D.cfg["dir"] / "state" / "offers.jsonl")[-20000:]
    sold_units = set()
    db = market_db.connect(D.cfg)
    try:
        for r in db.execute("select data from ledger where kind='settle' and ts>=?", (D.now - 86400,)):
            sold_units.add((json.loads(r["data"] or "null") or {}).get("unit"))
    finally:
        db.close()
    band = defaultdict(lambda: [0, 0])
    for o in our_offers:
        if o.get("t", 0) >= D.now - 86400 and o.get("list"):
            k = min(9, int(o["price"] / o["list"] * 10))
            band[k][0] += 1
            band[k][1] += o.get("unit") in sold_units
    fx = facts(D.cfg, shop)
    B = head(D, shop, "prices", full)
    B += [("h2", "1. 오늘 할 일"), todo_block([
        f"시장보다 싸게 파는 품목 {len(fx['under'])}개를 시장 가격에 맞추면 하루 약 {won(fx['under_total'])} 더",
        "가장 싼 가게보다 너무 비싼 품목은 손님이 비교 후 떠납니다: 아래 2번에서 사장님 칸이 '가장 싼 가게'보다 10%p 넘게 높은 품목 확인",
        "정가 대비 60~80% 구간이 가장 잘 팔리는 구간입니다 (아래 3번)"], full)]
    B += [("h2", "2. 품목·등급별 시장 가격 (정가 대비)"), ("table", [["품목·등급", "시장 중앙", "가장 싼 곳", "사장님", "거래 수"]] + rows_first(rows, full))]
    B += [("h2", "3. 가격대별 구매율 (정가 대비 몇 %에 제안했을 때 실제로 팔렸나)"),
          ("table", [["정가 대비", "제안", "팔린 비율"]] + rows_first([[f"{k * 10}~{k * 10 + 9}%", f"{v[0]}", f"{v[1] / max(v[0], 1):.0%}"] for k, v in sorted(band.items()) if v[0] >= 20], full))]
    B += [("h2", "4. 시장보다 싸게 파는 사장님 품목"),
          ("table", [["품목", "사장님", "시장", "맞추면 하루 더"]] + rows_first([[x["item"], f"{x['ours']:.0%}", f"{x['market']:.0%}", won(x["per_day"])] for x in fx["under"]] or [["해당 없음", "—", "—", "—"]], full))]
    return B


def lots(D, shop, full):
    unit, cnt, exp_mk, sup_mk = defaultdict(list), Counter(), Counter(), Counter()
    for ts, w, s_, q, tot in D.supply:
        if ts >= D.now - 86400 and q:
            unit[s_].append(tot / q / max((D.cat.get(s_) or {}).get("list") or 1, 1))
            sup_mk[s_] += tot
    for ts, w, s_, c in D.expire:
        if ts >= D.now - 86400:
            exp_mk[s_] += c
    sold = Counter(x[3] for x in D.day(0))
    shops = max(1, len({x[1] for x in D.day(0)}))
    fx = facts(D.cfg, shop)
    rows = []
    for s_, c in sup_mk.most_common(12):
        hrs = (D.cat.get(s_) or {}).get("hours") or 0
        per_shop_day = sold[s_] / shops
        hold = max(1, round(per_shop_day * min(hrs, 72) / 24 / 2)) if hrs else "—"
        rows.append([D.nm(s_, 22), f"{st.median(unit[s_]):.0%}" if unit[s_] else "—", f"{exp_mk[s_] / c:.0%}" if c else "—", f"{hrs}시간" if hrs else "—", f"{hold}"])
    B = head(D, shop, "lots", full)
    B += [("h2", "1. 오늘 할 일"), todo_block([
        f"사장님 폐기 원가 하루 {won(fx['waste_total'])}: 상위 품목부터 적정 보유량(아래 2번)만 두면 절반 이상 줄일 수 있습니다",
        "유통기한 2일 이하 품목은 한 번에 조금씩, 입고 창(20분)마다 나눠 사기",
        f"24시간 매입 {won(fx['dead_total'])}이 한 개도 안 팔렸습니다: 이런 품목은 다음 입고에서 빼기"], full)]
    B += [("h2", "2. 품목별 매입 단가·시장 폐기율·적정 보유량"), ("table", [["품목", "매입가(정가 대비)", "시장 폐기율", "유통기한", "적정 보유(가게당)"]] + rows_first(rows, full))]
    B += [("h2", "3. 사장님 폐기 상위 품목"), ("table", [["품목", "버린 원가", "같은 기간 판매"]] + rows_first([[x["item"], won(x["cost"]), f"{x['sold']}개"] for x in fx["waste"]], full))]
    return B


def share(D, shop, full):
    def shares(sec):
        c = Counter(x[1] for x in D.sales if x[0] >= D.now - sec)
        tot = max(1, sum(c.values()))
        return c, tot
    c1, t1 = shares(3600)
    c3, t3 = shares(3 * 3600)
    c24, t24 = shares(86400)
    rows = [[w, f"{c1[w] / t1:.0%}", f"{c3[w] / t3:.0%}", f"{n / t24:.0%}", f"{n}"] for w, n in c24.most_common(10)]
    by = defaultdict(list)
    for ts, w, b, s_, a, g in sorted(D.sales):
        by[b].append(w)
    nxt = Counter()
    for seq in by.values():
        for a, b in zip(seq, seq[1:]):
            if a == shop:
                nxt[b] += 1
    tot_n = max(1, sum(nxt.values()))
    hours = defaultdict(Counter)
    for ts, w, *_ in D.day(0):
        hours[time.gmtime(ts + 9 * 3600).tm_hour][w] += 1
    strong = [(h, c.most_common(1)[0][0]) for h, c in sorted(hours.items()) if c]
    mine_rank = next((i + 1 for i, (w, _) in enumerate(c24.most_common()) if w == shop), None)
    B = head(D, shop, "share", full)
    B += [("h2", "1. 오늘 할 일"), todo_block([
        f"사장님 가게 24시간 점유율 {c24[shop] / t24:.1%} ({mine_rank}위)",
        f"사장님 손님이 다음에 다시 사장님 가게에서 산 비율 {nxt[shop] / tot_n:.0%}: 나머지는 다른 가게로 갔습니다 (아래 3번)",
        "사장님이 약한 시간대에 강한 가게를 보고 그 시간 재고를 채우기 (아래 4번)"], full)]
    B += [("h2", "2. 가게별 점유율"), ("table", [["가게", "1시간", "3시간", "24시간", "24시간 거래"]] + rows_first(rows, full))]
    B += [("h2", "3. 사장님 손님이 다음에 산 곳 (이름 없이 횟수만)"),
          ("table", [["가게", "횟수", "비율"]] + rows_first([[w, f"{n}", f"{n / tot_n:.0%}"] for w, n in nxt.most_common(8)] or [["기록 없음", "—", "—"]], full))]
    B += [("h2", "4. 시간대별 가장 강한 가게 (KST)"), ("p", " · ".join(f"{h}시 {w}" for h, w in strong) if full else f"{strong[0][0]}시 {strong[0][1]} · 나머지는 전체판에" if strong else "—")]
    return B


def voice(D, shop, full):
    v = D.voice.get(shop) or {}
    fixes = {"재고": "있다고 한 물건은 실제 재고가 있을 때만 주문서를 주고, 없으면 다음 입고 시각을 말하기", "결제": "결제서를 한 번에 하나씩, 금액과 등급을 결제서와 똑같이",
             "기한": "기한이 하루도 안 남은 물건은 먼저 권하지 않기", "가격": "시장 가격과 비교해 너무 비싼 품목 조정", "불일치": "손님이 말한 품목을 1번으로, 다른 물건은 2번 이하로"}
    comp = sorted((v.get("complaints") or {}).items(), key=lambda kv: -kv[1])
    rows = [[w, f"{x.get('mentions', 0)}", ", ".join(f"{k} {n}" for k, n in (x.get("complaints") or {}).items()) or "—",
             ", ".join(f"{k} {n}" for k, n in (x.get("praise") or {}).items()) or "—"] for w, x in sorted(D.voice.items(), key=lambda kv: -kv[1].get("mentions", 0))[:8]]
    B = head(D, shop, "voice", full)
    B += [("h2", "1. 오늘 할 일 (손님 불만 순서대로)"), todo_block([f"{k} 불만 {n}건 → {fixes.get(k, '해당 응대 점검')}" for k, n in comp] or ["최근 불만 글 없음: 지금 응대를 유지"], full)]
    B += [("h2", "2. 사장님 가게에 대한 손님 글"), ("p", f"언급 {v.get('mentions', 0)}건 · 불만 {dict(comp) or '없음'} · 만족 {v.get('praise') or '없음'}")]
    B += [("table", [["손님 글 예시 (이름 없음)"]] + rows_first([[e] for e in (v.get("examples") or [])] or [["최근 글 없음"]], full))]
    B += [("h2", "3. 다른 가게와 비교 (최근 손님 글 100개)"), ("table", [["가게", "언급", "불만", "만족"]] + rows_first(rows, full))]
    return B


def finance(D, shop, full):
    rows_all = sorted(D.fin.values(), key=lambda r: -(r.get("pnl_since_start") or 0))
    me = D.fin.get(shop) or {}
    pos = next((i + 1 for i, r in enumerate(rows_all) if r.get("shop") == shop), None)
    top3 = [r for r in rows_all if r.get("shop") != shop][:3]
    skus = defaultdict(set)
    for ts, w, b, s_, a, g in D.day(0):
        skus[w].add(s_)
    ptl = defaultdict(list)
    for ts, w, b, s_, a, g in D.day(0):
        ptl[w].append(D.ratio(s_, a))
    def prof(w):
        r = D.fin.get(w) or {}
        return [w if (full or w == shop) else M, f"{len(skus[w])}", f"{st.median(ptl[w]):.0%}" if ptl[w] else "—", won(r.get("stock_cost_est")),
                f"{(r.get('expired_cost_24h') or 0) / max(r.get('revenue_24h') or 1, 1):.0%}"]
    rows = [[r["shop"], won(r.get("cash")), won(r.get("pnl_since_start")), f"{r.get('deals_24h')}", won(r.get("expired_cost_24h"))] for r in rows_all[:12]]
    B = head(D, shop, "finance", full)
    B += [("h2", "1. 오늘 할 일"), todo_block([
        f"사장님 가게 손익(시작 대비) {won(me.get('pnl_since_start'))}: 37곳 중 {pos}위",
        "돈 버는 가게 3곳의 공통점과 사장님 차이를 보고 가장 큰 차이부터 맞추기 (아래 3번)",
        "폐기율이 높으면 재고 규모를 줄이는 게 가장 빠른 개선입니다"], full)]
    B += [("h2", "2. 가게별 손익 순위 (현금 + 재고 원가 − 시작 자본)"), ("table", [["가게", "현금", "손익", "24시간 거래", "24시간 폐기"]] + rows_first(rows, full))]
    B += [("h2", "3. 돈 버는 가게 3곳과 사장님 비교"), ("table", [["가게", "파는 품목 수", "정가 대비 판매가", "재고 원가", "폐기율"]] + [prof(r["shop"]) for r in top3] + [prof(shop)])]
    return B


def bundle(D, shop, full):
    fx = facts(D.cfg, shop)
    B = head(D, shop, "bundle", full)
    B[0] = ("h1", f"{shop} · 자료 묶음 {'' if full else '(샘플)'}".strip())
    B += [("h2", "사장님 가게 할 일 TOP 5 (하루 효과)"), todo_block([
        f"폐기 줄이기: 하루 약 {won(fx['waste_total'] / 2)}", f"안 팔리는 품목 안 사기: 하루 약 {won(fx['dead_total'])} 매입 절약",
        f"시장 가격에 맞추기: 하루 약 {won(fx['under_total'])} 더", f"잘 팔리는데 없는 품목 {len(fx['lack'])}개 들이기",
        f"손님 많은 시간({', '.join(f'{h}시' for h in sorted(fx['busy']))}) 전에 재고 채우기"], full)]
    for m in ("demand", "prices", "lots", "share", "voice", "finance"):
        part = MENUS[m](D, shop, full)
        B += [("h2", f"── {TITLES[m]} ──")] + [b for b in part[3:]]
    return B


MENUS = {"demand": demand, "prices": prices, "lots": lots, "share": share, "voice": voice, "finance": finance, "bundle": bundle}


def write(cfg, shop, menu, blocks, full):
    safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", shop)
    out = cfg["dir"] / "state" / "infodesk" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M", time.gmtime(time.time() + 9 * 3600))
    stem = out / f"{safe}_{menu}_{'full' if full else 'preview'}_{stamp}"
    stem.with_suffix(".md").write_text(to_md(blocks), encoding="utf-8")
    stem.with_suffix(".tex").write_text(to_tex(blocks), encoding="utf-8")
    r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", str(out), str(stem.with_suffix(".tex"))],
                       capture_output=True, text=True, timeout=180)
    if r.returncode == 0:
        app = cfg["dir"] / "app" / "reports"
        app.mkdir(parents=True, exist_ok=True)
        (app / stem.with_suffix(".pdf").name).write_bytes(stem.with_suffix(".pdf").read_bytes())
        return stem
    print(menu, "PDF failed:", r.stdout[-500:])
    return stem


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("menu", choices=list(MENUS) + ["all"])
    ap.add_argument("shop")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    D = Data(cfg)
    for m in (list(MENUS) if a.menu == "all" else [a.menu]):
        summary, paras = narrate(cfg, MENUS[m](D, a.shop, True))          # Opus writes from the full data
        print(write(cfg, a.shop, m, with_narration(MENUS[m](D, a.shop, a.full), summary, paras, a.full), a.full))
