#!/usr/bin/env python3
"""A shop's rank-diagnosis PREVIEW report, as Markdown and PDF (user 11-26: "현재 상황은 그냥 알려주고, 위의 사람의 데이터와
순위 진단은 모자이크"). The shop's own numbers are shown; the shop above, the #1, which items lose, what to do and how
much are masked. The full report (--full) has everything and goes out only after payment.

    .venv/bin/python ops/consult_report.py "ddolcom 만물상"          preview -> state/infodesk/reports/<shop>_preview.{md,pdf}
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
    blocks.append(("h2", "2. 순위는 어떻게 정해지나 (샘플)"))
    blocks.append(("ul", ["현금이 가장 크게 들어갑니다. 다만 현금 순서만으로는 두 가게 순서를 80%만 맞힙니다.",
                          "재고에 묶인 돈이 많을수록 순위가 내려갑니다. 근거: 지금 1위 가게는 재고 원가 26만, 진열 26개뿐인데 현금이 더 많은 가게들보다 위에 있습니다.",
                          f"이런 요소들을 합친 저희 모델은 처음 보는 기록에서 두 가게 순서를 {pair:.0%}, 1위는 {str(top1).split('/')[1]}번 중 {str(top1).split('/')[0]}번 맞혔습니다."
                          if pair else "저희 모델은 board 기록과 장부·체인으로 역산했습니다."]))
    for key, title in (("vs_above", "3. 바로 위 가게와 비교"), ("vs_first", "4. 1위 가게와 비교")):
        o = b.get(key) or {}
        rows = [["지는 항목", "사장님", "상대 가게", "순위에 주는 영향"]]
        for g in (o.get("lose_on") or [])[:5]:
            neg = g["feature"] in ("expired", "grade_c", "neg", "own_dislikes")
            rows.append([mk(KO.get(g["feature"], g["feature"])), mk(won(abs(g["yours"]) if neg else g["yours"]) if abs(g["yours"]) >= 10 else f"{g['yours']:.2f}"),
                         mk(won(abs(g["theirs"]) if neg else g["theirs"]) if abs(g["theirs"]) >= 10 else f"{g['theirs']:.2f}"), mk(f"{g['contribution']:+.2f}")])
        blocks.append(("h2", f"{title}: {mk(o.get('shop') or '')}" if full else title))
        blocks.append(("table", rows))
    blocks.append(("h2", "5. 순위를 올리는 방법 (효과 큰 순서)"))
    blocks.append(("ol", [mk(t) for t in (d.get("how_to_rise") or [])] or [M, M, M]))
    blocks.append(("h2", "6. 목표"))
    gap = abs(((b.get("vs_above") or {}).get("lose_on") or [{}])[0].get("contribution") or 0)
    blocks.append(("p", f"한 계단 올라가려면 {mk(KO.get(((b.get('vs_above') or {}).get('lose_on') or [{}])[0].get('feature', ''), ''))} 쪽을 "
                        f"모델 점수로 {mk(f'{gap:.2f}')}만큼 줄여야 합니다."))
    if not full:
        blocks.append(("h2", "전체 진단 받는 법"))
        blocks.append(("ul", [f"맞춤 순위 진단 {price:,} 크레딧: 가린 부분 전부 (지는 항목 5개와 값, 위 가게·1위 이름, 고칠 순서, 목표 숫자)",
                              "yms979 가게 지갑 0xab33840eE021b48202F8C24Ac9b12d67422836F5 로 보내 주시면 입금 확인 후 바로 보내 드립니다",
                              "공개 자료(시장 장부·체인·포럼)로 만든 분석이며 손님 개인 정보는 없습니다"]))
    return cfg, safe, blocks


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
                 ("~", r"\textasciitilde{}"), ("^", r"\^{}"), ("→", r"$\rightarrow$")):
        s = s.replace(a, b)
    return s.replace(M, r"\rule[-0.2ex]{5em}{1.9ex}")


def to_tex(blocks):
    L = [r"\documentclass[10pt]{article}", r"\usepackage[a4paper,margin=18mm]{geometry}", r"\usepackage{fontspec}",
         r"\usepackage{xeCJK}", r"\xeCJKsetup{CJKspace=true}", r"\setCJKmainfont{UnDotum}", r"\setmainfont{UnDotum}", r"\usepackage{booktabs}", r"\usepackage{tabularx}",
         r"\usepackage{enumitem}", r"\setlength{\parindent}{0pt}", r"\setlength{\parskip}{4pt}", r"\begin{document}"]
    for kind, x in blocks:
        if kind == "h1":
            L.append(r"{\Large\bfseries " + tex_escape(x) + r"}\par\vspace{2pt}")
        elif kind == "h2":
            L.append(r"\vspace{6pt}{\large\bfseries " + tex_escape(x) + r"}\par")
        elif kind == "p":
            L.append(tex_escape(x) + r"\par")
        elif kind in ("ul", "ol"):
            env = "itemize" if kind == "ul" else "enumerate"
            L.append(r"\begin{" + env + r"}[leftmargin=1.5em,itemsep=1pt" + (",label=--" if kind == "ul" else "") + "]")
            L += [r"\item " + tex_escape(t) for t in x]
            L.append(r"\end{" + env + "}")
        elif kind == "table":
            n = len(x[0])
            L.append(r"\begin{tabularx}{\linewidth}{" + "l" + "X" * (n - 1) + r"}\toprule")
            L.append(" & ".join(r"\textbf{" + tex_escape(c) + "}" for c in x[0]) + r" \\ \midrule")
            L += [" & ".join(tex_escape(c) for c in r) + r" \\" for r in x[1:]]
            L.append(r"\bottomrule\end{tabularx}\par")
    L.append(r"\end{document}")
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("shop")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    cfg, safe, blocks = build(a.shop, a.full)
    out = cfg["dir"] / "state" / "infodesk" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{safe}_{'full' if a.full else 'preview'}"
    stem.with_suffix(".md").write_text(to_md(blocks), encoding="utf-8")
    stem.with_suffix(".tex").write_text(to_tex(blocks), encoding="utf-8")
    r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", str(out), str(stem.with_suffix(".tex"))],
                       capture_output=True, text=True, timeout=120)
    print(stem.with_suffix(".md"))
    print(stem.with_suffix(".pdf") if r.returncode == 0 else "PDF failed: " + r.stdout[-800:])
