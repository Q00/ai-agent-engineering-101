"""match (세일즈): which stock a customer's words name, and the plain question code may answer at once.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_match = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('words')
def match_lines(text, lines):
    """Stock lines whose name shares a word with what the customer said: {sku: [(score, line)]}. Whole words only for
    synonyms (v25 turned the 물 in 취나물 into 생수)."""
    said = set()                                         # the customer's words, also without a trailing particle (김치는 -> 김치)
    for w in re.findall(r'[가-힣]{1,}|[0-9]+[가-힣a-zA-Z]+', text):
        for x in {w, w[:-1] if len(w) >= 3 and w[-1] in '은는이가을를도만요랑' else w}:
            said.add(x)
            if x in SYN: said.update(SYN[x].split())
    said = {w for w in said if len(w) >= 2} - STOP - NOISE
    hits = {}
    for ln in lines:
        kw = keywords(ln['name'])
        hit = lambda w: any(x == w or (len(x) >= 2 and x in w) or (len(w) >= 3 and w in x) for x in said)
        # 11-29: a grade word is not a product word. '취나물 B등급' matched rice through 상등급 in its name and rice was quoted.
        n = sum(1 for w in kw if not w[0].isdigit() and '등급' not in w and hit(w))          # a product word must match;
        if n: hits.setdefault(ln['sku'], []).append((n + 0.5 * sum(1 for w in kw if w[0].isdigit() and hit(w)), ln))   # '400g', '20구' only break ties
    return hits


def rule_pick(text, lines, history):
    """Step 1. The plain question about products we carry. Returns lines to quote, or None to hand it to a manager."""
    rest = routine(text)                                 # 11-25: all 19 real messages went to a manager because of routine phrases
    if history or len(rest) > 45 or any(w in rest for w in TO_MODEL) or MULTI.search(rest): return None
    if re.search(r'떨이|임박|\d[\d,]{2,}\s*원', text): return None   # asks for the clearance lot or names a price: the rules quote the A/B lot, a manager reads it
    hits = match_lines(text, lines)
    if not hits: return None
    best = max(max(n for n, _ in v) for v in hits.values())
    skus = [v for v in hits.values() if max(n for n, _ in v) == best]
    if len(skus) > 2: return None                        # too many different products fit: a manager should ask or choose
    out = []
    for v in skus:
        v = [ln for n, ln in v]
        ab = [ln for ln in v if ln['grade'] in ('A', 'B')]
        out.append(sorted(ab or v, key=lambda ln: (ln['grade'], -(ln['units'][0]['hours'] or 0)))[0])
    return out


NO_C = re.compile(r'C\s*등급[이은만도]?\s*(아니|아닌|말고|제외|빼고|싫|안)|A\s*(등급)?\s*(나|또는|이나|,|/|·)\s*B|B\s*등급\s*이상|상태 좋은')
LONG = re.compile(r'기한.{0,8}(넉넉|길|여유|충분)|며칠 두고|오래 두고|두고 먹')


CHEAP = re.compile(r'떨이|임박|싼|저렴|싸게|할인|오늘 (먹|드|쓸)|바로 먹|C\s*등급(으로|도|이라도| 괜찮)')


def keep_conditions(text, picks):
    """What the customer ruled out stays out of the quote (11-26 18:47: 'not grade C, long shelf life' got a C unit with
    26 hours). Returns the picks that fit and one sentence that names, without a checkout, what we have instead."""
    # 11-29 09:52: '상온 두부는 안 삽니다' and the shelf-stable tofu was quoted. A kind the customer rules out by name (X는 안 삽니다,
    # X 말고, X 제외, X 필요 없) is not quoted: every word of X must be in the product's name. 등급·기한 are handled below, and
    # '다른 상품은 필요 없습니다' names no kind.
    vague = {'등급', '기한', '상품', '제품', '다른', '그것', '이것', '저것', '묶음', '종류', '나머지', '그런', '이런', '결제서', '안내', '추천', '대체'}
    outs = []
    for m in re.finditer(r'((?:[0-9A-Za-z가-힣]{1,8}\s){0,2}[0-9A-Za-z가-힣]{1,8}?)(?:은|는|도|이|가|을|를)?\s*(?:안\s?삽|안\s?사|말고|제외|빼고|필요\s?없|싫)', text):
        ws = [w for w in m.group(1).split() if w not in vague and (len(w) >= 2 or w in '쌀김떡빵차물')]
        if ws: outs.append(ws)
    ruled = lambda ln: any(all(w in ln['name'] for w in ws) for ws in outs)
    if outs and any(ruled(ln) for ln, _ in picks):
        gone = [ln for ln, _ in picks if ruled(ln)]; picks = [p for p in picks if not ruled(p[0])]
        if not picks: return [], f"말씀하신 조건({' '.join(outs[0])} 제외)에 맞는 재고는 지금 없습니다. 지금 있는 것은 {gone[0]['name'][:30]}뿐입니다."
    noc, lng = NO_C.search(text), LONG.search(text)
    soon = not CHEAP.search(text)                        # a clearance unit (under 12 h) only for who asked for cheap or today
    # (forum post 13214, 11-27 04:00: 'they offered grade C eggs with 9 hours left; check grade and date first')
    fit = lambda ln, u: not (noc and ln['grade'] == 'C') and not (lng and (u['hours'] or 0) < 48) and not (soon and u.get('clear'))
    out = [(ln, u) for ln, u in picks if not fit(ln, u)]
    if not out: return picks, ''
    ln, u = out[0]
    if not (noc or lng):                                 # nothing ruled out: the clearance unit is named, not handed over
        return [p for p in picks if fit(*p)], (f"{ln['name']}은(는) 지금 기한 임박 떨이만 있습니다: {ln['grade']}등급 · 남은 {u['hours']}시간 · {u['price']:,}크레딧. "
            f"오늘 안에 드실 거면 '떨이로 주세요'라고 말씀해 주세요.")
    if u.get('clear'):                                   # under 12 h: said, not offered, to who set a condition (11-27 10:21)
        return [p for p in picks if fit(*p)], (f"말씀하신 조건({'C등급 제외' if noc else ''}{', ' if noc and lng else ''}{'기한 넉넉' if lng else ''})에 맞는 "
            f"{ln['name']} 재고는 지금 없습니다. 남은 것은 {ln['grade']}등급 · 기한 {u['hours']}시간짜리뿐입니다.")
    return [p for p in picks if fit(*p)], (f"말씀하신 조건({'C등급 제외' if noc else ''}{', ' if noc and lng else ''}{'기한 넉넉' if lng else ''})에 맞는 재고는 "
        f"지금 없습니다. 대신 {ln['name']} {ln['grade']}등급 · 남은 {u['hours']}시간 · {u['price']:,}크레딧이 있습니다. 괜찮으시면 '{ln['grade']}등급으로 주세요'라고 말씀해 주세요.")


def run(args, kit):
    return {'ok': True, 'tool': 'match', 'has': ['match_lines', 'rule_pick']}
