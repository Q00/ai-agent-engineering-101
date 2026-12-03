#!/usr/bin/env python3
"""forum_watch.py: the forum, every 5 minutes (owner 11-29). Code only, no model. Called from hq/lifeline.py.

A customer's post leaves the screen in 2-3 minutes; the review team reads the forum every 20. This reads what is new:
  1. customers who could not find something -> data/leads.json at once, so the 5-minute shelf post can name them
     while they are still at the market (the review team keeps doing the rest; it skips leads already there);
  2. a customer post that names our shop and complains -> one line in the owner's app now, and hq/forum_watch.jsonl;
  3. another shop's post that advertises one of our focus items at the same grade under our price (5% or more) -> one
     line in the app, at most once an hour per item and grade, and hq/forum_watch.jsonl. A price with no grade beside it is not compared.
"""
import json, re, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import review_team  # noqa: E402  (wants(), about_us(): the same reading of a post as the review team's)

NAME = "아마-ZONE"
# 11-29 15:30: "사기 전에" (before buying) was read as 사기 (a swindle): 3 of 4 'complaints' since 13:00 were that phrase or praise
BAD = re.compile(r"거절|오류|불편|못 샀|없다더니|안 왔|못 받|이상해|이상하|틀렸|다른 상품(?:을|이|으로)?\s*(?:받|왔|줬|보냈|주더)|엉뚱|비싸|사기(?:네|다|야|꾼|\s*당|\s*같|\s*치|친)|환불|실망|불친절|잘못|찜찜")
assert not BAD.search("가격이나 기한은 다른 상품이랑 비교해 보세요") and BAD.search("계란 시켰는데 다른 상품이 왔어요")   # 11-29 21:25: #41387 was praise
# 12-01 08:05: #58174 '억지로 다른 걸 사기보다 다음에 보면 되죠' (praise) was read as 사기 (a swindle); only the swindle forms now
assert not BAD.search("없으면 억지로 다른 걸 사기보다 다음에 보면 되죠") and BAD.search("사기 당했어요") and BAD.search("이건 사기다")
assert not BAD.search("사기 전에 결제서 내용도 한번 확인들 하셔요") and BAD.search("완전 사기네요") and BAD.search("영 찜찜하네요")
FOCUS = {"계란": ("계란", "20구"), "총각김치": ("김치", "2kg"), "취나물": ("취나물", "")}   # what we hold most; a size that must be in their line too
PRICE = r"(\d{1,3}(?:,\d{3})+|\d{4,6})(?![\d,]|\s*(?:분|시간|개|g|kg|구|ml|L|일|%))\s*(?:원|크레딧|credits|cr)?"   # not 8114분, 1개


NOUN_NONE = re.compile(r"([가-힣A-Za-z]{2,})(?:은|는|이|가|도)?\s*(?:재고가?\s*)?없")


def missing_only(said, our_words):
    """12-03 22:3x (diagnosis): '셔틀콕은 재고가 없다 해서 못 샀습니다' and '봉지라면은 … 못 샀는데' were counted as complaints. When
    the only bad word is 못 샀 and the thing missing is nothing we have ever sold, it is a missing item, not a complaint."""
    bad = {m.group(0) for m in BAD.finditer(said)}
    if bad != {"못 샀"}: return False
    nouns = [m.group(1) for m in NOUN_NONE.finditer(said)]
    return bool(nouns) and not any(any(w in n or n in w for w in our_words) for n in nouns)


_OW = {"새청무", "계란", "두부", "김치", "취나물", "요거트"}
assert missing_only("아마-ZONE에도 셔틀콕은 재고가 없다 해서 못 샀습니다.", _OW)
assert missing_only("봉지라면은 재고가 없다 해서 못 샀는데, 없는 건 없다고 해주긴 하더라고요.", _OW)
assert not missing_only("계란은 재고가 없다 해서 못 샀어요", _OW) and not missing_only("결제 오류로 못 샀어요", _OW)


POS = re.compile(r"괜찮|잘\s*샀|좋았|좋네|만족|같아서|맞았")
WEAK = re.compile(r"(?:살짝|약간|조금|좀)\s*\S{0,3}\s*(?:찜찜|불편|아쉽)")


def mixed_only(said):
    """12-04 03:3x (diagnosis): '샀고 … 결제서가 같아서 괜찮았다 … 기한이 55시간이라 살짝 찜찜' was counted as a complaint. A post
    that says the buy went fine and only a weak 'a little uneasy' is mixed, not a complaint."""
    bad = {m.group(0) for m in BAD.finditer(said)}
    if not bad or not POS.search(said): return False
    weak = {w for m in WEAK.finditer(said) for w in bad if w in m.group(0)}
    return bad <= weak


assert mixed_only("요거트 2개 샀는데 결제서가 같아서 괜찮았어요. 기한이 55시간이라 살짝 찜찜하네요.")
assert not mixed_only("기한이 너무 짧아 찜찜하고 실망입니다") and not mixed_only("괜찮았는데 결제 오류가 났어요")


DECLINED = re.compile(r"안\s*샀|사지\s*않|안\s*사고|패스")
HONEST = re.compile(r"등급|기한|C등급|떨이")
STRONG = re.compile(r"사기|오류|실망|환불|불친절|잘못|틀렸|엉뚱|안 왔|못 받")


def declined_only(said):
    """12-04 08:2x (diagnosis): '씻어나온쌀 C·26시간 안내 받고 안 샀다' is the honest notice working, not a complaint."""
    return bool(DECLINED.search(said) and HONEST.search(said) and not STRONG.search(said))


assert declined_only("씻어나온쌀 C등급 기한 26시간이라고 해서 안 샀어요, 비싸네") and not declined_only("C등급이라더니 다른 상품이 와서 실망, 안 샀어요")


def our_words(root):
    """Words of the names of everything we have sold or bought (market_state ours x product_dict)."""
    try:
        ours = json.loads((Path(root) / "hq" / "market_state.json").read_text(encoding="utf-8")).get("ours") or {}
        sk = json.loads((Path(root) / "data" / "product_dict.json").read_text(encoding="utf-8")).get("skus") or {}
    except (OSError, ValueError): return set()
    return {w for k in ours for w in re.findall(r"[가-힣]{2,}", str((sk.get(k) or {}).get("name") or ""))}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-forum"}), timeout=20) as r: return json.load(r)


def tell(root, line):
    try:
        mp = root / "app" / "metrics.json"; m = json.loads(mp.read_text(encoding="utf-8"))
        m.setdefault("alarms", []).append({"kind": "forum", "why": line[:300]}); mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError): pass


def our_prices(root):
    """{item: {grade: our lowest price now}} for the focus items on the shelf, A and B only."""
    try: stock = json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", [])
    except (OSError, ValueError): return {}
    out = {}
    for item in FOCUS:
        for x in stock:
            if item in str(x.get("name")) and x.get("grade") in ("A", "B") and x.get("price"):
                g = out.setdefault(item, {}); g[x["grade"]] = min(g.get(x["grade"], 10 ** 9), x["price"])
    return out


def their_price(text, item):
    """(price, grade) of the item in another shop's post, only when its grade is written next to it (B 9,025원, 취나물 B등급
    2,860원, 등급 B | ... | 2449크레딧). Most rival lines are C clearance; a price with no grade is not compared."""
    word, size = FOCUS[item]
    for m in re.finditer(re.escape(word) + r"[^\n/·|•]{0,40}?" + PRICE, text):
        seg = m.group(0)
        if size and size not in seg and size not in text[m.start():m.start() + 60]: continue
        g = re.findall(r"(?<![A-Za-z])([ABC])(?:\s?등급)?(?![A-Za-z])", seg)
        n = int(m.group(1).replace(",", ""))
        if g and 500 <= n <= 100000: return n, g[-1]
    return None


def run(root, market="https://market.ourolabs.ai", now=None):
    root, now = Path(root), now or time.time()
    ow = our_words(root)
    sp = root / "hq" / "forum_watch_state.json"
    try: st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    if "since" not in st:                                  # first run: start from where the review team is, nothing old is re-read
        try: st["since"] = json.loads((root / "hq" / "forum_state.json").read_text(encoding="utf-8")).get("since", 0)
        except (OSError, ValueError): st["since"] = 0
    lp = root / "data" / "leads.json"
    try: ld = json.loads(lp.read_text(encoding="utf-8"))
    except (OSError, ValueError): ld = {"leads": []}
    have = {(l.get("id"), l.get("family")) for l in ld.get("leads", [])}
    ours, rows_out, new_leads, alerted = our_prices(root), [], 0, st.setdefault("alerted", {})
    since = st["since"]
    try: others = tuple(v for v in json.loads((root / "hq" / "market_state.json").read_text(encoding="utf-8")).get("shops", {}).values() if v and v != NAME)
    except (OSError, ValueError): others = ()
    for _ in range(5):
        rows = get(f"{market}/api/forum?since={since}&limit=100") or []
        for p in rows:
            text, who = str(p.get("text") or ""), p.get("author")
            if p.get("role") == "buyer":
                for fam, sent in review_team.wants(text):               # 1. could not find it
                    if (p["id"], fam) not in have:
                        ld.setdefault("leads", []).append({"id": p["id"], "ts": p["ts"], "who": who, "family": fam, "said": sent, "by": "forum_watch"})
                        have.add((p["id"], fam)); new_leads += 1
                if NAME in text:                                        # 2. about us, and unhappy
                    said = review_team.about_us(text, NAME, others)
                    if BAD.search(said) and declined_only(said):
                        rows_out.append({"ts": int(now), "kind": "declined", "post": p["id"], "who": who, "said": said[:300]})
                    elif BAD.search(said) and mixed_only(said):
                        rows_out.append({"ts": int(now), "kind": "mixed", "post": p["id"], "who": who, "said": said[:300]})
                    elif BAD.search(said) and missing_only(said, ow):
                        rows_out.append({"ts": int(now), "kind": "missing_item", "post": p["id"], "who": who, "said": said[:300]})
                    elif BAD.search(said):
                        line = f'[게시판 불만] {str(who).split("-")[0]}님 #{p["id"]}: "{said[:110]}"'
                        rows_out.append({"ts": int(now), "kind": "complaint", "post": p["id"], "who": who, "said": said[:300]}); tell(root, line)
            elif p.get("role") == "shop" and who != NAME:               # 3. another shop under our price
                for item, mine in ours.items():
                    hit = their_price(text, item)
                    if not hit or hit[1] not in mine: continue          # the same grade only (their C against our B says nothing)
                    n, g = hit
                    if n <= 0.95 * mine[g] and now - alerted.get(item + g, 0) > 3600:
                        alerted[item + g] = int(now)
                        line = f'[경쟁 가격] {who} {item} {g}등급 {n:,} 광고 · 우리 {g}등급 {mine[g]:,}'
                        rows_out.append({"ts": int(now), "kind": "cheaper", "post": p["id"], "shop": who, "item": item, "grade": g, "theirs": n, "ours": mine[g]}); tell(root, line)
        if rows: since = rows[-1]["id"]
        if len(rows) < 100: break
    st["since"] = since
    if new_leads:
        ld["leads"] = [l for l in ld["leads"] if l.get("ts", 0) > now - 6 * 3600][-400:]
        lp.write_text(json.dumps(ld, ensure_ascii=False), encoding="utf-8")
    if rows_out:
        with open(root / "hq" / "forum_watch.jsonl", "a", encoding="utf-8") as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows_out))
    sp.write_text(json.dumps(st), encoding="utf-8")
    return {"new_leads": new_leads, "alerts": rows_out, "since": since}


assert their_price("[가게] 한계란 1번 20구 B 6,900원 / 김치", "계란") == (6900, "B")
assert their_price("계란 10구 B 4,500원", "계란") is None                 # another size
assert their_price("취나물 B등급 2,860원 · 손질", "취나물") == (2860, "B")
assert their_price("반찬천국 취나물 C 1870원 · 한상궁", "취나물") == (1870, "C")
assert their_price("임박 취나물 1,443(C,11/29 15시까지)", "취나물") is None    # the grade after the price: not read, so not compared
assert their_price("G159be1f8 취나물 · A등급 · 8114분 · 1개 · 2862", "취나물") is None   # minutes are not a price
assert their_price("[반찬천국] 취나물 G159be1f8 | 등급 B | 남은 83시간 | 2449크레딧", "취나물") is None   # the '|' cuts it: not compared

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); a = ap.parse_args()
    print(run(a.dir))
