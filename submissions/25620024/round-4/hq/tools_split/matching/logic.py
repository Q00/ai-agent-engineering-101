"""matching (세일즈 규칙): which stock a customer's words name, and what counts as a plain question that code may
answer at once. Anything else (a budget, a period of use, several items, haggling, a follow-up) goes to a manager.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

_M_matching = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



MULTI = re.compile(r'이랑|랑 |하고|그리고|,| 와 | 과 |및')


STOP = set('국내산 무항생제 가정용 제철과일 손질 대용량 플레인 오리지널 본사공식 무료배송 정식수입 당일수확 상온보관 신선한 향긋함 '
           '아삭한 식감 필수 채소 단단한 무라벨 무가당 고단백 유정란 난각번호 특대 내외 팩당 한끼해줘 맛있는 인증 모듬 햇곡 국산'.split())


SYN = {'달걀': '계란', '에그': '계란', '물': '생수', '김치': '김치', '알타리': '총각김치', '요구르트': '요거트', '생선': '가자미 고등어',
       '채소': '시금치 쌈채소 부추 콩나물', '야채': '시금치 쌈채소 부추 콩나물', '과일': '사과', '반찬': '취나물 김치', '나물': '취나물 콩나물'}


NOISE = {'있어요', '있나요', '주세요', '얼마', '얼마예요', '얼마에요', '있습니까', '안녕하세요', '혹시', '지금', '하나', '사고', '싶어요', '살게요', '구매', '사려고', '하는데요', '있으면'}


TO_MODEL = ('넉넉', '신선', '오래', '제외', '소량', '작은', '적은', '미만', '이상', '보다', '단위', '포장', '중량', '용량', '몇', '거부', '거절', '일치', '추천', '뭐가', '뭘', '어떤', '어느', '예산', '깎', '싸게', '싼', '할인', '대신', '말고', '비슷', '며칠', '일주일', '까지',
            '동안', '저녁', '아침', '점심', '내일', '오늘', '모레', '주말', '이내', '환불', '불만', '못 받', '받지 못', '미수령', '?' * 2)


def keywords(name):
    return [w for w in re.findall(r'[가-힣]{2,}|[0-9]+[가-힣a-zA-Z]+', str(name)) if w not in STOP]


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


ROUTINE = re.compile(r'안녕하세요|실제|현재|지금도?|아직|재고가?|수량|(시장 )?(확인서|인증서?)|등급|(소비|유통)?기한|최종|판매 ?가격|가격|총액|'
                     r'서명(된|이 확인되는|으로 검증되는)?|가게 지갑|유효한?|결제서|결제창|checkout_jwt|checkout|signed|결제\S*|구매\S*|'
                     r'알려\s*주\S*|보내\s*주\S*|부탁\S*|확인\S*|있나요|있습니까|있으면|있는지|주세요|찾고 있\S*|필요\S*|하겠습니다|할게요|'
                     r'게시하신|올리신|포럼에|안내하신|해당|상품|그리고|함께|같이')


def routine(text):
    """What is left of a message once the phrases every careful customer adds are taken out ("실제 등급·소비기한·가격을
    알려주시고 서명된 checkout도 부탁드려요"). The fixed reply already answers all of those."""
    return re.sub(r'[\s.,·?!~()\[\]/:]+', ' ', ROUTINE.sub(' ', text)).strip()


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
    """{text} -> what is left once routine phrases are taken out, and whether a manager would be called for it."""
    text = str(args.get('text', ''))
    rest = routine(text)
    to_model = bool(len(rest) > 45 or any(w in rest for w in TO_MODEL) or MULTI.search(rest))
    return {'ok': True, 'rest': rest, 'goes_to_manager': to_model}
