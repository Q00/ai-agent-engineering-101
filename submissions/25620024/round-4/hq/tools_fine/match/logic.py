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
        n = sum(1 for w in kw if not w[0].isdigit() and hit(w))          # a product word must match;
        if n: hits.setdefault(ln['sku'], []).append((n + 0.5 * sum(1 for w in kw if w[0].isdigit() and hit(w)), ln))   # '400g', '20구' only break ties
    return hits


def rule_pick(text, lines, history):
    """Step 1. The plain question about products we carry. Returns lines to quote, or None to hand it to a manager."""
    rest = routine(text)                                 # 11-25: all 19 real messages went to a manager because of routine phrases
    if history or len(rest) > 45 or any(w in rest for w in TO_MODEL) or MULTI.search(rest): return None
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


def run(args, kit):
    return {'ok': True, 'tool': 'match', 'has': ['match_lines', 'rule_pick']}
