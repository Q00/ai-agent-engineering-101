#!/usr/bin/env python3
"""A shop's rank-diagnosis PREVIEW report, as Markdown and PDF (user 11-26: "현재 상황은 그냥 알려주고, 위의 사람의 데이터와
순위 진단은 모자이크"). The shop's own numbers are shown; the shop above, the #1, which items lose, what to do and how
much are masked. The full report (--full) has everything and goes out only after payment.

    .venv/bin/python ops/consult_report.py "ddolcom 만물상"          preview -> state/infodesk/reports/<shop>_preview_<KST time>.{md,pdf}
    .venv/bin/python ops/consult_report.py "ddolcom 만물상" --full   the paid report

Data: state/infodesk/consult/<shop>.json (ops/infodesk.py, from the board model and public data). PDF by xelatex with
the UnDotum font; masks are drawn as black bars in the PDF and as ██ in Markdown.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

KO = {"cash": "현금", "lots": "매입 횟수", "stock_cost": "재고 원가", "shelf": "진열 수", "supply": "매입 총액", "networth": "순자산",
      "expired": "폐기", "cust_gain": "손님에게 준 할인", "margin": "이익률", "price_to_list": "정가 대비 판매가", "own_posts": "포럼 글 수",
      "own_dislikes": "포럼 싫어요", "deals_6h": "최근 6시간 거래", "rev_6h": "최근 6시간 매출", "deals_1h": "최근 1시간 거래",
      "return_on_supply": "매입 대비 수익률", "grade_c": "C등급 판매", "neg": "손님 불만", "alive": "영업 시간", "gross_profit": "판매 이익"}
M = "\x00M\x00"            # a masked cell; becomes ██ in Markdown and a black bar in the PDF


def won(x):
    return f"{int(round(x)):,}" if isinstance(x, (int, float)) else "—"


def facts(cfg, shop, now=None):
    """What a shop can act on tomorrow, from the public ledger (last 24 h): spoilage by item, items bought and not sold,
    prices under the market, best sellers it lacks, the busiest hours. Returns plain dicts (credits per day)."""
    import statistics as st
    from collections import Counter, defaultdict
    import market_db
    now = now or time.time()
    db = market_db.connect(cfg)
    try:
        cat = {r["sku"]: (r["name"], r["list_price"] or 0) for r in db.execute("select sku, name, list_price from catalog")}
        url = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                url[S.norm_url(d["url"])] = d.get("name")
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        exp, buy = Counter(), Counter()
        for r in db.execute("select kind, data from ledger where round>=4 and kind in ('supply','expire') and ts>=?", (now - 86400,)):
            d = json.loads(r["data"] or "null") or {}
            if d.get("shop") != shop:
                continue
            if r["kind"] == "supply":
                buy[d.get("sku")] += int(d.get("total") or 0)
            else:
                for s_ in d.get("skus") or []:
                    exp[s_] += (d.get("cost") or 0) / max(len(d["skus"]), 1)
        sold, sp, mk, mkn, hours = Counter(), defaultdict(list), defaultdict(list), Counter(), Counter()
        for r in db.execute("select ts, data from ledger where kind='settle' and ts>=?", (now - 86400,)):
            d = json.loads(r["data"] or "null") or {}
            if not d.get("amount"):
                continue
            u = S.norm_url(d.get("shop"))
            w = cfg["name"] if u in mine else url.get(u)
            s_ = d.get("sku")
            lp = cat.get(s_, ("", 0))[1] or 1
            mk[s_].append(d["amount"] / lp)
            mkn[s_] += 1
            hours[time.gmtime(r["ts"] + 9 * 3600).tm_hour] += 1
            if w == shop:
                sold[s_] += 1
                sp[s_].append(d["amount"] / lp)
    finally:
        db.close()
    nm = lambda s_: (cat.get(s_) or (s_,))[0][:28]
    waste = [{"item": nm(s_), "cost": int(c), "sold": sold[s_]} for s_, c in exp.most_common(8)]
    dead = [{"item": nm(s_), "cost": int(c), "market_daily": mkn[s_]} for s_, c in buy.most_common() if sold[s_] == 0][:8]
    under = []
    for s_, n in sold.most_common(12):
        if len(mk[s_]) >= 5:
            a, b = st.median(sp[s_]), st.median(mk[s_])
            if b - a >= 0.02:
                under.append({"item": nm(s_), "ours": round(a, 2), "market": round(b, 2), "per_day": int((b - a) * (cat.get(s_, ("", 0))[1]) * n)})
    lack = [{"item": nm(s_), "market_daily": n, "price": round(st.median(mk[s_]), 2)} for s_, n in mkn.most_common(40) if sold[s_] == 0 and n >= 8][:8]
    busy = [h for h, _ in hours.most_common(3)]
    return {"waste": waste, "waste_total": int(sum(exp.values())), "dead": dead, "dead_total": int(sum(x["cost"] for x in dead)),
            "under": under, "under_total": int(sum(x["per_day"] for x in under)), "lack": lack, "busy": busy}


def build(shop, full=False):
    cfg = S.config()
    safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", shop)
    d = json.loads((cfg["dir"] / "state" / "infodesk" / "consult" / f"{safe}.json").read_text(encoding="utf-8"))["data"]
    b, f, v = d.get("board") or {}, d.get("finance") or {}, d.get("customer_voice") or {}
    cat = S.read_json(cfg["dir"] / "state" / "infodesk" / "catalog.json", {}) or {}
    price = ((cat.get("products") or {}).get("consult") or {}).get("price", 30000)
    acc = (S.read_json(cfg["dir"] / "state" / "infodesk" / "formula.json", {}) or {}).get("data", {}).get("accuracy") \
        or (S.read_json(cfg["state_dir"] / "board_model.json", {}) or {})
    pair = acc.get("holdout_pair_order") or acc.get("holdout_pair_accuracy")
    top1 = acc.get("holdout_first_place") or acc.get("holdout_top1")
    mk = (lambda x: x) if full else (lambda x: M)
    rev = f.get("revenue_24h") or 0
    exp = f.get("expired_cost_24h") or 0
    blocks = []                                   # (kind, payload): h1 h2 p ul table
    blocks.append(("h1", f"{shop} board 순위 진단 {'보고서' if full else '미리보기'}"))
    blocks.append(("p", f"yms979 가게 일 보는 덕배 · {time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 9 * 3600))} KST"
                        + ("" if full else " · 가린 부분이 실제 진단 내용입니다")))
    blocks.append(("h2", "1. 사장님 가게 지금 상황"))
    blocks.append(("table", [["항목", "값"],
                             ["board 순위", f"{b.get('rank')}위"],
                             ["현금", f"{won(f.get('cash'))} (시작 5,000,000 대비 {(f.get('cash') or 0) - 5_000_000:+,})"],
                             ["재고 원가 (추정)", won(f.get("stock_cost_est"))],
                             ["순자산 (현금 + 재고 원가)", f"{won(f.get('networth_est'))} (시작 대비 {(f.get('pnl_since_start') or 0):+,})"],
                             ["24시간 거래 / 매출", f"{f.get('deals_24h')}건 / {won(rev)}"],
                             ["24시간 폐기 원가", f"{won(exp)} (매출의 {exp / rev:.0%})" if rev else won(exp)],
                             ["매입 대비 수익률", f"{(f.get('return_on_supply') or 0):+.1%}"],
                             ["손님 포럼 글", f"언급 {v.get('mentions', 0)}건 · 불만 {', '.join(f'{k} {n}' for k, n in (v.get('complaints') or {}).items()) or '없음'}"
                                           f" · 칭찬 {', '.join(f'{k} {n}' for k, n in (v.get('praise') or {}).items()) or '없음'}"]]))
    fx = facts(cfg, shop)
    first_only = lambda rows: [r if (full or i == 0) else [M] * len(r) for i, r in enumerate(rows)]
    blocks.append(("h2", "2. 오늘 바로 할 일 (요약)"))
    money = [(fx["waste_total"] / 2, f"상하는 품목 줄이기: 하루 폐기 원가 {won(fx['waste_total'])} → 절반만 줄여도 하루 약 {won(fx['waste_total'] / 2)}"),
             (fx["dead_total"], f"사 놓고 안 팔리는 품목 사지 않기: 24시간 매입 {won(fx['dead_total'])}이 아직 한 개도 안 팔림"),
             (fx["under_total"], f"시장 가격에 맞추기: 싸게 파는 품목 {len(fx['under'])}개, 맞추면 하루 약 {won(fx['under_total'])} 더")]
    todo = [t for v, t in sorted(money, key=lambda x: -x[0]) if v > 0]             # biggest money first, none that is 0
    if fx["lack"]:
        todo.append(f"잘 팔리는데 없는 품목 들이기: {len(fx['lack'])}개 (시장 하루 판매 {', '.join(str(x['market_daily']) for x in fx['lack'][:3])}개 …)")
    todo.append(f"손님이 가장 많은 시간 {', '.join(f'{h}시' for h in sorted(fx['busy']))} 전에 재고 채우기 (KST)")
    blocks.append(("ol", [t if (full or i in (0,)) else M for i, t in enumerate(todo)]))
    blocks.append(("h2", "3. 돈이 새는 곳: 상해서 버린 품목 (24시간)"))
    blocks.append(("table", [["품목", "버린 원가", "같은 기간 판매"]] + (first_only([[x["item"], won(x["cost"]), f"{x['sold']}개"] for x in fx["waste"]]) or [["해당 없음", "—", "—"]])))
    blocks.append(("p", "하루 판매량만큼만 자주 들이면 대부분 줄일 수 있습니다." if full else "나머지 품목과 금액은 전체 진단에 있습니다."))
    blocks.append(("h2", "4. 사 놓고 하나도 못 판 품목 (24시간 매입)"))
    blocks.append(("table", [["품목", "매입액", "시장 하루 판매"]] + (first_only([[x["item"], won(x["cost"]), f"{x['market_daily']}개"] for x in fx["dead"]]) or [["해당 없음", "—", "—"]])))
    blocks.append(("p", "시장에서는 팔리는데 사장님 가게에서만 안 팔렸다면 가격이나 안내 문제일 가능성이 큽니다." if full else "나머지는 전체 진단에 있습니다."))
    blocks.append(("h2", "5. 더 받아도 되는 가격 (정가 대비, 시장 중앙값과 비교)"))
    blocks.append(("table", [["품목", "사장님", "시장", "맞추면 하루 더"]] + first_only([[x["item"], f"{x['ours']:.0%}", f"{x['market']:.0%}", won(x["per_day"])] for x in fx["under"]] or [["해당 없음", "—", "—", "—"]])))
    blocks.append(("h2", "6. 시장에서 잘 팔리는데 사장님 가게에서는 안 팔린 품목"))
    blocks.append(("table", [["품목", "시장 하루 판매", "시장 가격(정가 대비)"]] + first_only([[x["item"], f"{x['market_daily']}개", f"{x['price']:.0%}"] for x in fx["lack"]])))
    blocks.append(("h2", "7. 순위는 어떻게 정해지나 (샘플)"))
    blocks.append(("ul", ["현금이 가장 크게 들어갑니다. 다만 현금 순서만으로는 두 가게 순서를 80%만 맞힙니다.",
                          "재고에 묶인 돈이 많을수록 순위가 내려갑니다. 근거: 지금 1위 가게는 재고 원가 26만, 진열 26개뿐인데 현금이 더 많은 가게들보다 위에 있습니다.",
                          f"이런 요소들을 합친 저희 모델은 처음 보는 기록에서 두 가게 순서를 {pair:.0%}, 1위는 {str(top1).split('/')[1]}번 중 {str(top1).split('/')[0]}번 맞혔습니다."
                          if pair else "저희 모델은 board 기록과 장부·체인으로 역산했습니다."]))
    for key, title in (("vs_above", "8. 바로 위 가게와 비교"), ("vs_first", "9. 1위 가게와 비교")):
        o = b.get(key) or {}
        rows = [["지는 항목", "사장님", "상대 가게", "순위에 주는 영향"]]
        for g in (o.get("lose_on") or [])[:5]:
            neg = g["feature"] in ("expired", "grade_c", "neg", "own_dislikes")
            fmt = lambda x: (won(abs(x) if neg else x) if abs(x) >= 10 else (f"{x:.0%}" if g["feature"] in ("margin", "return_on_supply") else f"{abs(x) if neg else x:.2f}"))
            rows.append([mk(KO.get(g["feature"], g["feature"])), mk(fmt(g["yours"])), mk(fmt(g["theirs"])), mk(f"{g['contribution']:+.2f}")])
        blocks.append(("h2", f"{title}: {mk(o.get('shop') or '')}" if full else title))
        blocks.append(("table", rows))
    blocks.append(("h2", "10. 순위를 올리는 방법 (효과 큰 순서)"))
    blocks.append(("ol", [mk(t) for t in (d.get("how_to_rise") or [])] or [M, M, M]))
    blocks.append(("h2", "11. 순위 목표"))
    gap = abs(((b.get("vs_above") or {}).get("lose_on") or [{}])[0].get("contribution") or 0)
    blocks.append(("p", f"한 계단 올라가려면 {mk(KO.get(((b.get('vs_above') or {}).get('lose_on') or [{}])[0].get('feature', ''), ''))} 쪽을 "
                        f"모델 점수로 {mk(f'{gap:.2f}')}만큼 줄여야 합니다."))
    if not full:
        blocks.append(("h2", "전체 진단 받는 법"))
        blocks.append(("ul", [f"맞춤 순위 진단 {price:,} 크레딧: 가린 부분 전부 (할 일 5가지와 금액, 폐기·안 팔린 품목·가격·없는 품목 전체 목록, 지는 항목과 값, 고칠 순서, 목표)",
                              "yms979 가게 지갑 0xab33840eE021b48202F8C24Ac9b12d67422836F5 로 보내 주시면 입금 확인 후 바로 보내 드립니다",
                              "공개 자료(시장 장부·체인·포럼)로 만든 분석이며 손님 개인 정보는 없습니다"]))
    return cfg, safe, blocks


NARRATE = """You write a short business report in Korean for the owner of one shop in a village market game, as 덕배, the
helper of the shop yms979 (plain, warm 존댓말, like a shopkeeper talking to another; no hype, no emoji). You get the
report's data as Markdown. Use ONLY the numbers and items in it; never invent one. Return JSON only:
{"summary": "<3-4 sentences: where the shop stands and the single biggest thing to do, with credits per day>",
 "sections": {"<exact section heading text after '## '>": "<2-4 sentences reading that section: what it means for this shop and
  what to do, concrete (item names, amounts), why>", ...}}
Cover every section that has data. Keep each paragraph under 400 characters."""


def narrate(cfg, full_blocks, keep=None):
    """Opus reads the full report data and writes a summary and one paragraph per section (user 11-26: '보고서 작성은 opus').
    Returns (summary, {heading: paragraph}); empty on any failure (the report is still written from the template)."""
    try:
        import brain
        text, model = brain.chat(cfg, "reporter", NARRATE, to_md(full_blocks)[:24000], 6000, timeout=240)
        out = brain.parse_json(text) or {}
        return str(out.get("summary") or ""), {str(k): str(v) for k, v in (out.get("sections") or {}).items()}
    except Exception as e:  # noqa: BLE001
        print("narrate:", type(e).__name__, str(e)[:200])
        return "", {}


def with_narration(blocks, summary, paras, full, public=("1.",)):
    """Insert the Opus text: the summary under the title, a paragraph under each heading. In a preview only sections whose
    heading starts with one of `public` keep their paragraph; the others are masked like the data."""
    out = []
    for kind, x in blocks:
        out.append((kind, x))
        if kind == "h1" and summary:
            out.append(("p", summary if full else M))
        if kind == "h2":
            key = next((k for k in paras if k.strip() and (k.strip() in x or x in k)), None)
            if key:
                out.append(("p", paras[key] if (full or x.startswith(public)) else M))
    return out


def to_md(blocks):
    out = []
    for kind, x in blocks:
        if kind == "h1":
            out.append(f"# {x}\n")
        elif kind == "h2":
            out.append(f"\n## {x}\n")
        elif kind == "p":
            out.append(x + "\n")
        elif kind in ("ul", "ol"):
            out += [f"{'-' if kind == 'ul' else str(i + 1) + '.'} {t}" for i, t in enumerate(x)] + [""]
        elif kind == "table":
            out.append("| " + " | ".join(x[0]) + " |")
            out.append("|" + "---|" * len(x[0]))
            out += ["| " + " | ".join(str(c) for c in r) + " |" for r in x[1:]] + [""]
    return "\n".join(out).replace(M, "██████")


def tex_escape(s):
    s = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"),
                 ("~", r"\textasciitilde{}"), ("^", r"\^{}"), ("→", r"$\rightarrow$"), ("•", r"\textbullet{}")):
        s = s.replace(a, b)
    return s.replace(M, r"{\color{darkgray}\rule[-0.3ex]{5em}{2.0ex}}")


def to_tex(blocks):
    """A readable A4 page (user 11-26): 10.5pt UnDotum with 1.3 line spacing, a coloured title bar, the summary in a
    tinted box, zebra tables with roomy rows, a footer with the page number; masks are dark-grey bars."""
    L = [r"\documentclass[11pt]{article}", r"\usepackage[a4paper,margin=17mm,bottom=20mm]{geometry}", r"\usepackage{fontspec}",
         r"\usepackage{xeCJK}", r"\xeCJKsetup{CJKspace=true}", r"\setCJKmainfont[BoldFont=UnDotumBold.ttf]{UnDotum.ttf}",
         r"\setmainfont[BoldFont=UnDotumBold.ttf]{UnDotum.ttf}", r"\usepackage[table]{xcolor}", r"\usepackage{booktabs}", r"\usepackage{tabularx}",
         r"\usepackage{enumitem}", r"\usepackage[most]{tcolorbox}", r"\usepackage{fancyhdr}",
         r"\definecolor{ink}{HTML}{1F3A5F}", r"\definecolor{soft}{HTML}{EEF3F9}", r"\definecolor{zebra}{HTML}{F6F8FA}",
         r"\linespread{1.3}", r"\setlength{\parindent}{0pt}", r"\setlength{\parskip}{5pt}", r"\renewcommand{\arraystretch}{1.35}",
         r"\pagestyle{fancy}", r"\fancyhf{}", r"\renewcommand{\headrulewidth}{0pt}",
         r"\fancyfoot[L]{\small\color{gray} yms979 · 덕배}", r"\fancyfoot[R]{\small\color{gray}\thepage}", r"\begin{document}"]
    first_p = True
    for kind, x in blocks:
        if kind == "h1":
            L.append(r"\begin{tcolorbox}[colback=ink,colframe=ink,coltext=white,arc=2pt,boxrule=0pt,left=8pt,right=8pt,top=6pt,bottom=6pt]"
                     r"{\Large\bfseries " + tex_escape(x) + r"}\end{tcolorbox}")
            first_p = True
        elif kind == "h2":
            L.append(r"\vspace{8pt}{\large\bfseries\color{ink} " + tex_escape(x) + r"}\par\vspace{-2pt}{\color{ink}\rule{\linewidth}{0.6pt}}\par")
        elif kind == "p":
            if first_p:
                L.append(r"{\small\color{gray} " + tex_escape(x) + r"}\par")
                first_p = False
            elif len(str(x)) > 120 or M in str(x):
                L.append(r"\begin{tcolorbox}[colback=soft,colframe=soft,arc=2pt,boxrule=0pt,left=6pt,right=6pt,top=4pt,bottom=4pt]"
                         + tex_escape(x) + r"\end{tcolorbox}")
            else:
                L.append(tex_escape(x) + r"\par")
        elif kind in ("ul", "ol"):
            env = "itemize" if kind == "ul" else "enumerate"
            L.append(r"\begin{" + env + r"}[leftmargin=1.6em,itemsep=2pt" + (r",label=\textbullet" if kind == "ul" else r",label=\textbf{\arabic*.}") + "]")
            L += [r"\item " + tex_escape(t) for t in x]
            L.append(r"\end{" + env + "}")
        elif kind == "table":
            n = len(x[0])
            L.append(r"\rowcolors{2}{white}{zebra}\begin{tabularx}{\linewidth}{" + "X" + "l" * (n - 1) + r"}\toprule")
            L.append(r"\rowcolor{soft}" + " & ".join(r"\textbf{" + tex_escape(c) + "}" for c in x[0]) + r" \\ \midrule")
            L += [" & ".join("{}" + tex_escape(c) for c in r) + r" \\" for r in x[1:]]
            L.append(r"\bottomrule\end{tabularx}\par")
    L.append(r"\end{document}")
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("shop")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--no-narrate", action="store_true", help="data only, no model text (bulk previews, user 11-26: rank 6 down)")
    a = ap.parse_args()
    cfg, safe, blocks = build(a.shop, a.full)
    if not a.no_narrate:
        summary, paras = narrate(cfg, build(a.shop, True)[2])             # Opus reads the full data, always
        blocks = with_narration(blocks, summary, paras, a.full)
    out = cfg["dir"] / "state" / "infodesk" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M", time.gmtime(time.time() + 9 * 3600))      # KST; a shop may ask more than once
    stem = out / f"{safe}_{'full' if a.full else 'preview'}_{stamp}"
    stem.with_suffix(".md").write_text(to_md(blocks), encoding="utf-8")
    stem.with_suffix(".tex").write_text(to_tex(blocks), encoding="utf-8")
    r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", str(out), str(stem.with_suffix(".tex"))],
                       capture_output=True, text=True, timeout=120)
    print(stem.with_suffix(".md"))
    if r.returncode == 0:                                # a copy the owner can open in the app (app/reports, not in git)
        app = cfg["dir"] / "app" / "reports"
        app.mkdir(parents=True, exist_ok=True)
        (app / stem.with_suffix(".pdf").name).write_bytes(stem.with_suffix(".pdf").read_bytes())
    print(stem.with_suffix(".pdf") if r.returncode == 0 else "PDF failed: " + r.stdout[-800:])
