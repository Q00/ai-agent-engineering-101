"""forum_menu: a short forum post of what we really hold, at the price a checkout will carry, every ~5 minutes.

Why (rank-up 11/26): customers have no A2A card, so a shop cannot write to them first. What a customer reads before
choosing a shop is the forum: each visit shows the newest shop posts, cut to 160 characters each, in about 1,300
characters (house/customer.py forum_text). The top shops post every 5 minutes (the market's limit for a shop) with a
price list; we posted about twice an hour, only after a restock. This keeps one line of ours in that view.

Prices: the shown price per SKU and grade lives in logs/quotes.json (the shared quote block that check_item_inventory,
restock_shoutout and private_checkout read). Goal (4) (operator 11/25) says to price a grade at what the same SKU and
grade recently settled for on the public ledger. Before a post, a grade we hold whose stored quote is missing or above
that 24 h median (3 or more settles) is requoted to max(its floor, the median). The floor is restock_shoutout's
(dearest unit's cost + gas + fee) / 0.99, so nothing is offered below it. Water keeps its fixed price: it is never
requoted here.

Posting (q8, 11/26 19:3x): a customer sees only the newest ~7 shop posts (160 characters each), about 3 minutes
of forum, so the menu takes every market slot (POST_GAP) it can. It holds back only around the window's own restock
post: while a supply window is open, AFTER_WINDOW after it, AFTER_WINDOW_LONG when restock_shoutout has no entry for
it yet (its entries come 1-2 minutes into the window), SOON before a window opens (so our slot is free again early
in the window), and while a restocked window's post is still to come: ANNOUNCE_WAIT when it names customers (the
window's own names: waitlist, waited, regular), ANNOUNCE_GRACE otherwise (the menu then shows that stock itself). Only when our newest post on the forum is
at least POST_GAP old. Items: soonest to expire first (EXPIRING hours), then the most units we hold, then market sales. The market applies its own forum rules. Turn the menu off without a
restart by creating ops/forum_menu.off; posts and skips are logged to logs/forum-menu.jsonl (a skip once per reason
change or 10 minutes). No wallet, no payment, no customer names. The lines of each post that went up (SKU, grade,
price, and for a clearance line its unit and expiry) are kept for UNITS_KEEP in logs/forum-menu-units.json, so
check_item_inventory can mark the unit a customer read on the forum (11/27 05fcd1d5).
"""
import json
import math
import os
import re
import statistics
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = 'https://market.ourolabs.ai'  # used when the kit's Market has no base
POST_GAP = 305              # the market allows one shop post per 5 minutes
ANNOUNCE_WAIT = 600         # a restocked window whose post names customers keeps the menu quiet this long (q8: every
                            # restock post seen on 11/26 went up within 5 s of its 'restocked' entry, or never)
ANNOUNCE_GRACE = 300        # ... and one that names nobody: its post is the agent's to make first, then the menu's
BACKFILL = 16000            # ledger rows read once at start (about two days), 500 a page, 1.1 s apart
SKIP_LOG = 600              # the same skip reason is logged again after this long
TICK = 30                   # how often the thread looks
AFTER_WINDOW = 90
AFTER_WINDOW_LONG = 180       # no restock entry yet for the window that closed: hold the slot this long
SOON = POST_GAP - 50          # a post this close to the next window's opening would still hold the slot inside it
EXPIRING = 48                 # hours: stock this close to its date is shown first
SHORT = 3                     # hours: a line with less left goes after every other line of the post (메인 11/27 03:5x:
                              # the market settles almost nothing this close to its date; nothing is hidden or refused)
LONG = 10                     # hours: up to LEAD_LONG lines with this long left (or no date) lead the post (11/27 06:40
LEAD_LONG = 2                 # check: of 880 market settles only 8 had under 10 h left, and two customers turned down the
                              # 3-5 h clearance lines; clearance lines still follow them; order only, prices unchanged)
LEAD_AB = 24                  # hours: the lead is first filled with lines not on clearance, of a LEAD_GRADES grade, with
LEAD_GRADES = ('A', 'B')      # this long left or no date (11/27 12:40 check: 20/20 posts led by 10-24 h clearance lines,
                              # 86% of market settles had 24 h+ left); too few: the LONG rule fills the rest. Order only
LOW_MAX = 2                   # (rank-max 12/02: 1 -> 2, the second only with LOW_SECOND_H or less left)
LOW_SECOND_H = 6              # hours: a second clearance or C line needs a unit this close to its date
# lines on clearance or of a grade outside LEAD_GRADES: at most LOW_MAX per post (메인
                              # 11/27 18:10 check: 17/17 posts B2·C3, 51/85 lines C, 3/29 sales C, 24 asks without C·임박)
WINDOW_SPAN = 900             # an entry this long before the window's last open tick belongs to it
SETTLE_TTL = 48 * 3600      # settles kept: 48 h for the cash-out fallback median (메인 11/27 15:2x)
SETTLE_SPAN = 24 * 3600     # the medians and the popularity order read the last 24 h of them
MIN_SETTLES = 3             # settles of one SKU and grade before its median counts
VIEW = 160                  # a customer sees the first 160 characters of a shop post
UNITS_FILE = 'forum-menu-units.json'   # logs/: the lines of our recent posts, read by check_item_inventory (11/27 05fcd1d5)
UNITS_KEEP = 3 * 3600       # posts older than this are dropped from it
UNITS_MAX = 40              # and at most this many are kept (one post per 5 minutes: about 3 hours)
TAIL = ' — 말씀하시면 바로 결제서 드려요'
FIXED_PRICE = ('생수', '샘물', '삼다수', '먹는물', '아이시스', '백산수', '에비앙', '워터', 'water', 'Water')
FIXED_SKU = ('G00b8acf0',)      # 생수 2L: never requoted (operator: the water price stays as it is)
# --- shared display name block (대표님 11/27 01:26; same text in ops/forum_menu.py, check_item_inventory, write_shop_card, refresh_full_card, restock_shoutout; ops/test_display_name.py)
# One rule for every place that shows an item's name (forum menu, check_item_inventory, the card and its 떨이 list):
# a product word, then every size and pack token of the catalog name (g·kg·ml·L·구·개·팩·병·입·마리·미·박스…, and a
# bare ×3 count) as written, never cut by characters; only the product word is short. display_names() names a whole
# shop at once so two items never read the same; display_check() is a separate rule check with its own reading of the
# name (① no two items alike ② every size/pack token kept ③ a kind word kept when the name has one).
DN_UNITS = r'(kg|mg|ml|cc|g|l|리터|개입|구|입|팩|개|병|판|캔|봉|펫|마리|미|박스|매|장|롤)'
DN_SIZE = re.compile(r'(?<![0-9.])((?:\d+(?:\.\d+)?\s*[~\-]\s*)?\d+(?:\.\d+)?)\s*' + DN_UNITS + r'(?![a-wyz](?<=[glc][a-wyz]))(?!국|월|년)'
                     r'(?!(?<=구)[성역간])(?!(?<=입)니)(?!(?<=미)[터역])(?!(?<=장)[어미])(?!(?<=롤)케)'
                     r'(?!(?<=\s[가-힣])(?!세트|묶음)[가-힣])(?!(?<=\s[가-힣]{2})(?!세트|묶음)[가-힣])', re.I)   # 3 병아리콩: a word, not 3병   # 1.4kg내외, 2L6병
DN_TIMES = re.compile(r'(?:(?<=[가-힣)\]])|(?<=kg|mg|ml|cc)|(?<=[0-9][gl]))\s*(?:(?:세트|박스)\s*)?[x×X*]\s*(\d+)(?![\d.])'
                      r'(?!\s*' + DN_UNITS + r')', re.I)   # 10개세트X3, 1kgx3: a bare count, ×3
DN_MORE = re.compile(r'\s*(?:(?:세트|박스)\s*)?[x×X*]\s*(\d+)(?![\d.])(?!\s*' + DN_UNITS + r')', re.I)   # 2 L x 6, x5 x2
DN_MEASURE = ('kg', 'mg', 'g', 'ml', 'cc', 'l')
DN_KINDS = ('실큰두부', '실크두부', '연두부', '순두부', '메추리알', '깻잎김치', '총각김치', '열무김치', '깍두기', '백김치', '파김치',
            '갓김치', '물김치', '두유', '그릭요거트', '돼지갈비', '소갈비', 'LA갈비', '족발', '보쌈', '돈까스',
            '불고기', '제육', '항정살', '갈매기살', '원두커피', '믹스커피', '커피믹스', '드립백커피', '캡슐커피')
DN_WORDS = [('총각김치', '총각김치'), ('배추김치', '배추김치'), ('포기김치', '배추김치'), ('김치', '김치'), ('계란', '계란'),
            ('유정란', '계란'), ('등급란', '계란'), ('특란', '계란'), ('대란', '계란'), ('달걀', '계란'), ('삼겹살', '삼겹살'),
            ('목살', '목살'), ('둥굴레차', '둥굴레차'), ('취나물', '취나물'), ('시금치', '시금치'), ('콩나물', '콩나물'),
            ('두부', '두부'), ('쌈채소', '쌈채소'), ('샐러드', '샐러드채소'), ('가자미', '가자미'), ('고등어', '고등어'),
            ('커피', '커피'), ('요거트', '요거트'), ('우유', '우유'), ('생수', '생수'), ('사과', '사과'), ('감귤', '감귤'),
            ('단호박', '단호박'), ('컵라면', '컵라면'), ('라면', '라면'), ('씻어나온쌀', '쌀'), ('백미', '쌀'), ('쌀', '쌀'),
            ('단팥빵', '단팥빵'), ('찰보리빵', '찰보리빵'), ('빵', '빵'), ('고구마스틱', '고구마스틱'), ('크래커', '크래커'),
            ('그래놀라', '그래놀라'), ('과자', '과자'),
            ('오뚜기밥', '즉석밥'), ('햇반', '즉석밥'), ('한돈', '돼지고기'), ('돼지', '돼지고기'), ('녹차', '녹차'),
            ('허브차', '허브차'), ('깻잎', '깻잎'), ('애호박', '애호박'), ('양파', '양파'), ('감자', '감자'),
            ('된장', '된장'), ('청국장', '청국장'), ('콜라', '콜라'), ('식혜', '식혜'), ('조미김', '김'), ('오이', '오이'),
            ('방울토마토', '방울토마토'), ('토마토', '토마토'), ('단감', '단감'), ('블루베리', '블루베리'), ('치킨', '치킨'),
            ('보리차', '보리차'), ('보리', '보리'), ('볼락', '볼락'), ('젓갈', '젓갈'), ('액젓', '액젓'), ('노가리', '노가리'), ('프레첼', '프레첼'), ('양갱', '양갱'),
            ('오믈렛', '오믈렛'), ('크런치바', '크런치바'), ('에너지바', '에너지바'), ('초코바', '초코바'), ('버섯탕', '버섯탕'),
            ('야채컵', '야채컵'), ('찹쌀떡', '찹쌀떡'), ('치즈케이크', '치즈케이크'),
            ('밑반찬', '밑반찬'), ('지리멸치', '지리멸치'), ('멸치', '멸치'), ('볶음고추장', '볶음고추장'), ('고추장', '고추장'),
            ('바나나', '바나나'), ('해장국', '해장국'), ('선지국', '선지국'), ('즉석국', '즉석국'),
            ('현미', '현미'), ('잡곡', '잡곡'), ('꿀땅콩', '꿀땅콩'), ('땅콩', '땅콩'), ('견과류', '견과류'),
            ('치아바타', '치아바타'), ('오징어', '오징어'),
            ('냉장고', '냉장고'), ('건조기', '건조기'), ('청소기', '청소기'), ('전자레인지', '전자레인지'),
            ('매트리스', '매트리스'), ('세탁기', '세탁기'), ('공기청정기', '공기청정기'), ('소파', '소파'),
            ('모니터', '모니터'), ('비즈니스TV', 'TV'), ('소형TV', 'TV'), ('TV', 'TV')]
DN_TAILS = ('탕', '케이크', '주스', '생수')   # 갈비탕, 초코 케이크, 토마토 주스: the word that ends in it (콤부차 after DN_WORDS)
DN_NOT_TAIL = ('사탕', '설탕', '명차', '홍차티백')
DN_ALONE = ('배', '귤', '무', '파', '김', '떡', '밤', '감', '쌀')   # one-syllable kinds: only as a word by itself (나주 배 5kg)
DN_NOT_IT = ('과자', '만두', '호떡', '떡', '면', '사발', '전분', '주스', '스낵', '칩', '양념', '소스', '라떼', '음료', '쿠키', '케이크',
             '국수', '즙', '식빵', '스틱', '찌개')
DN_SKIP = re.compile(r'^(\d{2,4}년산?|\d{2}년|유기농|국내산|국산|정식수입|산지직송|당일수확|무농약|본사공식|햅쌀|햇곡|Fresh|'
                     r'내외|이상|이하|미만|짜리|덤|세트|무료배송|볶음용|고소하고|인기|듬뿍|간편|\d+(?:\.\d+)?\w*|[A-Za-z]+)$')
DN_WORD_MAX = 8


def dn_norm(name):
    """The name as the rules read it: NFKC (㎏ ㎖ ℓ, full-width), ⅹ ✕ as ×, 1,000 as 1000; None is ''."""
    import unicodedata
    s = unicodedata.normalize('NFKC', '' if name is None else str(name))
    s = re.sub(r'[ⅹ✕✖]', '×', s)
    return re.sub(r'(?<=\d),(?=\d{3}(?!\d))', '', s)


def dn_num(num):
    """'1.50' -> '1.5', '007' -> '7', '4 ~ 6' -> '4~6'."""
    parts = [x.strip() for x in re.split(r'[~\-]', num)]
    return '~'.join(x.rstrip('0').rstrip('.') if '.' in x else x.lstrip('0') or '0' for x in parts)


def dn_tokens(name):
    """[(key, text, start, end)]: each size or pack token of the name once, in order (a range as 4~6미), and each bare
    count after a size or a word (key ('3', '×')); a count after a size already given is that size's again, not more."""
    s, out, seen = dn_norm(name), [], set()
    hits = {m.start(): (m.end(), m.group(1), m.group(2).lower()) for m in DN_SIZE.finditer(s)}
    for m in DN_TIMES.finditer(s):
        hits.setdefault(m.start(), (m.end(), m.group(1), '×'))
    for a in sorted(hits):                              # 생수 2 L x 6, 라면 120g x5 x2: the count right after a hit
        end = hits[a][0]
        while True:
            m = DN_MORE.match(s, end)
            if not m or any(x < m.end() and hits[x][0] > m.start() for x in hits if x != a and x >= end):
                break
            hits.setdefault(m.start(), (m.end(), m.group(1), '×'))
            end = m.end()
    rows = []
    for a in sorted(hits):
        b, num, unit = hits[a]
        num, unit = dn_num(num), 'l' if unit == '리터' else unit
        rows.append(((num, unit), '×' + num if unit == '×' else num + ('L' if unit == 'l' else unit), a, b))
    pairs, size, held = set(), None, None
    for row in rows:                                    # 1kg x3 (1kg x3): one; 500g x2 + 500g x3: both, each with its size
        key = row[0]
        if key[1] != '×':
            size, held = key, None
            if key in seen:
                held = row                              # a size given before: again only if a new count follows it
                continue
            seen.add(key)
            out.append(row)
            continue
        if (size, key[0]) in pairs:
            continue
        pairs.add((size, key[0]))
        if held:
            out.append(held)
            held = None
        out.append(row)
    return out


def dn_size(name):
    """'300g×5팩', '2L×6병,1팩', '10개×3': every token as written; a pack count right after a size joins it with ×."""
    s, toks, text = dn_norm(name), dn_tokens(name), ''
    for i, (key, t, a, b) in enumerate(toks):
        if key[1] == '×':
            text += t
        elif i and re.fullmatch(r'\s*[x×X*]?\s*', s[toks[i - 1][3]:a]) and key[1] not in DN_MEASURE:
            text += '×' + t
        else:
            text += (', ' if text[-1:].isdigit() else ',' if text else '') + t   # 135g×2, 150g: never read as 2,150
    return text


def dn_kind(name):
    """The kind word of the first name word that ends in one (실큰두부 in '실큰두부 300g … 연두부 순두부', 두유 in 완전두유),
    or ''; a word that only contains it is another thing (두유과자, 순두부찌개)."""
    for w in dn_words(name):
        hit = [k for k in DN_KINDS if w.endswith(k)]
        if hit:
            return max(hit, key=len)
    return ''


def dn_words(name):
    n = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', dn_norm(name))
    n = re.sub(r'[x×*]\s*\d+[가-힣]*', ' ', DN_SIZE.sub(' ', n), flags=re.I)     # 라면x20봉: a count, not a word (1kgx3 사과 keeps 사과)
    n = re.sub(r'(?<=[가-힣])[x×*](?=\s|$)', ' ', n)                                   # the x left of 라면x20봉
    words = (re.sub(r'[^0-9A-Za-z가-힣+]', '', x) for x in re.split(r'[\s/,]+', n))
    words = (w if DN_SKIP.match(w) else re.sub(r'[\d+]+$', '', w) for w in words)   # 국산100% is 국산: no digit runs into the size
    return [w for w in words if w and not re.fullmatch(r'[\d+]+', w)]


def dn_word(name):
    """The product word: the kind word when there is one, else the made thing (두부과자), else a customer word for a
    keyword, else a one-syllable kind standing alone (나주 배), else the first word that is not a year, a Latin brand
    or a selling word. Only this part is ever shortened."""
    kind = dn_kind(name)
    if kind:
        return kind
    words = dn_words(name)
    tail = dn_tail(words, DN_TAILS)
    if tail:
        return tail
    made = next((w for w in words if any(x in w for x in DN_NOT_IT) and w not in DN_NOT_IT
                 and not DN_SKIP.match(w) and not w.endswith('용')), None)   # 10스틱 is a count, 주스용 사과 is 사과   # 양념 치킨: 양념 alone is not it
    if made:
        return made.replace('+', '')[:DN_WORD_MAX]
    for key, word in DN_WORDS:
        for w in words:
            if w.endswith(key) and len(w) - len(key) <= 3:
                return word
    for key, word in DN_WORDS:
        for w in words:
            if key in w and not any(x in w.replace(key, '', 1) for x in DN_NOT_IT):
                return word
    tail = dn_tail(words, ('차',))                                  # 콤부차, 청보리차 (보리 커피 is 커피 above)
    if tail:
        return tail
    alone = next((w for w in words if w in DN_ALONE), None)
    if alone:
        return alone
    first = next((w for w in words if not DN_SKIP.match(w)), words[0] if words else '')
    return first.replace('+', '')[:DN_WORD_MAX]


def dn_tail(words, tails):
    for i, w in enumerate(words):
        t = next((t for t in tails if w.endswith(t)), None)
        if not t or DN_SKIP.match(w) or w.endswith(DN_NOT_TAIL) or (t == '차' and len(w) < 3):
            continue
        if w == t and t in ('케이크', '주스') and i and not DN_SKIP.match(words[i - 1]):
            w = words[i - 1] + w                                   # 초코 케이크, 토마토 주스: the two words
        if w != t:
            return w.replace('+', '')[-DN_WORD_MAX:]
    return ''


# P9 (survey-fix-1208, 12/05 17:55 남정욱-3bad: '[마녀바스켓] 양념 LA 돼지갈비 1kg' was shown as 돼지고기/돼지갈비 1kg and
# the customer said it was not what he ordered): a use word of the name stays in front of the product word. 양념 only
# before it (순두부찌개 양념 is the sauce itself); 구이용·찌개용 anywhere (생 삼겹살 구이용).
DN_USE = ('양념', '구이용', '찌개용')
DN_USE_AFTER = ('구이용', '찌개용')


def dn_use(name, word=None):
    """The use word (양념 / 구이용 / 찌개용) the shown name keeps in front of the product word, or ''."""
    word = dn_word(name) if word is None else word
    if not word:
        return ''
    before = True
    for w in dn_words(name):
        if before and (word in w or w in word):
            pre = w[:-len(word)] if w.endswith(word) and w != word else ''
            if pre in DN_USE:
                return pre                                  # 양념돼지갈비 written as one word
            before = False
            continue
        if w in DN_USE and w not in word and (before or w in DN_USE_AFTER):
            return w
    return ''


def display_name(name):
    word = dn_word(name)
    return dn_use(name, word) + word + dn_size(name)


def dn_own(name, base, others):
    """A word of this name that none of the others has: a plain word, else one in brackets or with a number (one letter
    tags too: (A) / (B)), else two words together; sizes are never the word. None when there is none."""
    def plain(w):
        return re.sub(r'[^0-9A-Za-z가-힣]', '', DN_SIZE.sub('', w))
    own = [w for w in dn_words(name) if not DN_SKIP.match(w) and w != base and not any(w in o for o in others)]
    own = next((w for w in own if base in w), None) or next(iter(own), None)   # 백진주쌀 before 밥이
    if own:
        return own
    raw = [plain(x) for x in re.split(r'[\s/,()\[\]]+', dn_norm(name))]
    raw = [w for w in raw if w and not re.fullmatch(r'\d+', w) and w != base]
    own = next((w for w in raw if len(w) >= 2 and not any(w in o for o in others)), None)
    if own:
        return own
    tags = [plain(t) for t in re.findall(r'[(\[]([^)\]]{1,3})[)\]]', dn_norm(name))]
    own = next((t for t in tags if t and not any(re.search(r'[(\[]\s*' + re.escape(t) + r'\s*[)\]]', o) for o in others)), None)
    if own:
        return own
    return next((a + b for i, a in enumerate(raw) for b in raw[i + 1:]
                 if a not in b and b not in a and not any(a in o and b in o for o in others)), None)


def display_names(names):
    """{sku: name} -> {sku: shown}. Items that would read the same get a word of their own name that the others do not
    have ('씻어나온쌀5kg', '백미쌀5kg'), never cut; any shown name still alike, with these or any other item, ends in the
    last 4 characters of its SKU (계란20구·7c8b), so no two items of a shop ever read the same."""
    names = {k: dn_norm(v) for k, v in names.items()}
    shown = {k: display_name(v) for k, v in names.items()}
    groups = {}
    for k, v in shown.items():
        groups.setdefault(v, []).append(k)
    for v, ks in groups.items():
        if len(ks) < 2:
            continue
        for k in ks:
            others = [names[o] for o in ks if o != k]
            base = dn_word(names[k])
            own = dn_own(names[k], base, others)
            if own:
                own = own.replace('+', '')
                cut = next((n for n in range(len(base) - 1, 0, -1) if own.endswith(base[:n])), 0)   # 유럽샐러드+샐러드채소
                shown[k] = (own if base in own else own + base[cut:]) + dn_size(names[k])
    by = {}
    for k in sorted(shown, key=str):
        by.setdefault(shown[k], []).append(k)
    for v, ks in by.items():
        if len(ks) > 1:
            n = 4
            while n < max(len(str(k)) for k in ks) and len({str(k)[-n:] for k in ks}) < len(ks):
                n += 1                                  # Gaaaa1111 / Gbbbb1111: as long as it takes to differ
            for k in ks:
                shown[k] = f'{v}·{str(k)[-n:]}'
    seen = {}
    for k in sorted(shown, key=str):
        seen.setdefault(shown[k], []).append(k)
    for v, ks in seen.items():
        if len(ks) > 1:                                 # still alike (1 and '1', a name that reads like a tail)
            for k in ks:
                shown[k] = f'{v}·{k!r}'
    return shown


def dn_check_tokens(name):
    """The rule check's own reading (not dn_tokens/DN_SIZE): the name is cut into number runs and the letters right
    after each; a number counts when those letters start with a unit of its own list, unless a longer word starts there
    (6개국, 3개월, 3구성, 2입니다, 6미터); a ×N or xN after a size or a Korean word is a count. Returns {(num, unit)}."""
    import unicodedata
    s = unicodedata.normalize('NFKC', '' if name is None else str(name))
    s = s.replace('ⅹ', '×').replace('✕', '×').replace('✖', '×')
    units = {'kg': 'kg', 'mg': 'mg', 'ml': 'ml', 'cc': 'cc', 'g': 'g', 'l': 'l', '리터': 'l', '개입': '개입', '구': '구',
             '입': '입', '팩': '팩', '개': '개', '병': '병', '판': '판', '캔': '캔', '봉': '봉', '펫': '펫', '마리': '마리',
             '미': '미', '박스': '박스', '매': '매', '장': '장', '롤': '롤'}
    not_unit = ('개국', '개월', '개년', '구성', '구역', '구간', '입니', '미터', '미역', '장어', '장미', '롤케', '판매', '봉지')
    out, i, n = set(), 0, len(s)
    while i < n:
        if not s[i].isdigit() or (i and (s[i - 1].isdigit() or (s[i - 1] == '.' and i > 1 and s[i - 2].isdigit()))):
            i += 1
            continue
        m = re.compile(r'\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?').match(s, i)   # 1,000g is one number; 2,4캔 two
        j, num = m.end(), m.group(0).replace(',', '')
        r = re.compile(r'\s*[~\-]\s*(\d+(?:\.\d+)?)').match(s, j)      # 4~6미: the range is the size
        if r:
            j, num = r.end(), num + '~' + r.group(1)
        k = j
        while k < n and s[k] == ' ':
            k += 1
        word = ''
        while k < n and (s[k].isalpha()):
            word += s[k]
            k += 1
        low = word.lower()
        hit = None
        if low and low[0].isascii():
            lat = re.match(r'[a-z]+', low).group(0)
            for u in ('kg', 'mg', 'ml', 'cc', 'g', 'l'):
                if lat == u or (lat.startswith(u) and lat[len(u)] == 'x'):
                    hit = u
                    break
        elif not any(low.startswith(w) for w in not_unit):
            hit = next((u for u in sorted(units, key=len, reverse=True) if low.startswith(u)), None)
            han = re.match(r'[가-힣]*', low).group(0)
            if hit and k - len(word) > j and han not in (hit, hit + '세트', hit + '묶음'):   # 3 병아리콩: a word
                hit = None
            hit = units[hit] if hit else None
        if hit:
            v = '~'.join(x.rstrip('0').rstrip('.') if '.' in x else x.lstrip('0') or '0' for x in num.split('~'))
            out.add((v, hit))
        i = j
    for m in re.finditer(r'[x×X*]\s*(\d+)', s):
        a = m.start()
        while a and s[a - 1] == ' ':
            a -= 1
        before = re.sub(r'\s+', '', s[max(0, a - 12):a]).lower()       # 2 L x 6: the size before, spaces out
        after = s[m.end():m.end() + 3].lstrip().lower()
        if any(after.startswith(u) for u in units) or (m.end() < n and s[m.end()] in '.'):
            continue                                    # 300g x 5팩: a size of its own, read above
        if before.endswith(('세트', '박스')):
            before = before[:-2]
        if (before and ('가' <= before[-1] <= '힣' or before[-1] in ')]')) or re.search(r'(kg|mg|ml|cc|\d[gl])$', before):
            out.add((m.group(1).lstrip('0') or '0', '×'))
    return out


def dn_check_kinds(name):
    """The rule check's own kind word: the longest kind of its own list that the first word ending in one ends with
    (outside [shop tags] and (notes)), as {kind: words that show it}; {} when no word ends in one."""
    kinds = {'실큰두부': ('실큰두부',), '실크두부': ('실크두부',), '연두부': ('연두부',), '순두부': ('순두부',),
             '총각김치': ('총각김치',), '열무김치': ('열무김치',), '포기김치': ('포기김치', '배추김치'), '두부': ('두부',), '두유': ('두유',), '김치': ('김치',), '깍두기': ('깍두기',), '계란': ('계란',), '달걀': ('달걀', '계란'),
             '우유': ('우유',), '요거트': ('요거트',), '커피': ('커피',), '양갱': ('양갱',), '오믈렛': ('오믈렛',), '탕': ('탕',),
             '케이크': ('케이크',), '생수': ('생수',), '주스': ('주스',), '라면': ('라면', '면'), '그래놀라': ('그래놀라',),
             '크래커': ('크래커',), '고등어': ('고등어',), '가자미': ('가자미',), '삼겹살': ('삼겹살',), '목살': ('목살',), '돼지갈비': ('돼지갈비', '갈비'), '족발': ('족발',), '보쌈': ('보쌈',), '돈까스': ('돈까스',), '불고기': ('불고기',),
             '사과': ('사과',), '감귤': ('감귤',), '노가리': ('노가리',), '젓갈': ('젓갈',), '액젓': ('액젓',), '식혜': ('식혜',),
             '콜라': ('콜라',), '빵': ('빵',)}
    n = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', '' if name is None else str(name))
    found = []
    for i, w in enumerate(x for x in re.split(r'[\s/,+]+', n) if x.strip()):
        w = re.sub(r'[^가-힣]', '', w)
        hit = [k for k in kinds if w.endswith(k)] if w and not w.endswith(('사탕', '설탕')) else []
        if hit:
            found.append((i, max(hit, key=len), w))
    if not found:
        return {}
    first = found[0]
    if first[0] == 0 and len(first[2]) > len(first[1]) and len(found) > 1:   # 연세우유 … 두유: the first word is the brand
        first = found[1]
    k = first[1]
    return {k: kinds[k]}


def display_check(names, shown):
    """{sku: [why]} for items whose shown name breaks a rule: ① another item reads the same ② a size/pack token of the
    name is missing ③ the name has a kind word and the shown name does not show it."""
    bad, by = {}, {}
    for k, v in shown.items():
        by.setdefault(v, []).append(k)
    for k, v in shown.items():
        why = []
        if len(by[v]) > 1:
            why.append('같은 표시 ' + v)
        have = dn_check_tokens(v)
        lost = ['×' + a if u == '×' else a + ('L' if u == 'l' else u)
                for a, u in sorted(dn_check_tokens(names.get(k))) if (a, u) not in have]
        if lost:
            why.append('용량·묶음 빠짐 ' + ','.join(lost))
        kinds = dn_check_kinds(names.get(k))
        if kinds and not any(x in v for shows in kinds.values() for x in shows):
            why.append('종류어 빠짐 ' + '/'.join(sorted(kinds)))
        if why:
            bad[k] = why
    return bad


def dn_live(units, now=None):
    """The units still good at now (no date, or a date after now); all of them when now is None."""
    out = []
    for u in units or []:
        if not isinstance(u, dict):
            continue
        e = u.get('expires_at')                         # as _fresh: 0 or no date is none
        if now is None or not (isinstance(e, (int, float)) and not isinstance(e, bool) and 0 < e <= now):
            out.append(u)
    return out


def shop_names(units, now=None):
    """{sku: shown name}, by the shared display name block (대표님 11/27 01:26): the SKUs on sale at now named among
    themselves (every place names the shop the same way; review r3 I5), a SKU with nothing on sale among all."""
    names = {}
    for u in units or []:
        if isinstance(u, dict) and u.get('sku') and u['sku'] not in names:
            names[u['sku']] = str(u.get('name') or u['sku'])
    if now is None:
        return display_names(names)
    on = {u.get('sku') for u in dn_live(units, now)}
    out = display_names({k: v for k, v in names.items() if k in on})
    every = display_names(names)
    used = set(out.values())
    for k in sorted((k for k in names if k not in on), key=str):   # nothing on sale: named among all, never like another
        v, n = every[k], 4
        while v in used:
            v = f'{every[k]}·{str(k)[-n:]}' if n <= len(str(k)) else f'{every[k]}·{k!r}·{len(used)}'
            n += 1
        used.add(v)
        out[k] = v
    return out


def shop_check(units):
    """(shown, bad): the shop's shown names and display_check over all of them — run before each forum post."""
    names = {}
    for u in units:
        if isinstance(u, dict) and u.get('sku') and u['sku'] not in names:
            names[u['sku']] = str(u.get('name') or u['sku'])
    shown = display_names(names)
    return shown, display_check(names, shown)
# --- end shared display name block


label = display_name          # one name rule for the whole shop (대표님 11/27 01:26); build_text names the shop at once


def load_quote_block(path):
    """restock_shoutout's logic.py, run in its own namespace (as the tool runner and its tests do)."""
    ns = {'__name__': 'restock_shoutout_logic'}
    exec(compile(Path(path).read_text(encoding='utf-8'), str(path), 'exec'), ns)
    return ns


class Settles:
    """Recent settles from the public ledger: sku -> grade -> [(ts, amount)], plus counts per SKU."""

    def __init__(self):
        self.rows, self.last, self.at = {}, None, None   # seq -> (ts, sku, grade, amount or None); at: last add's now

    def add(self, rows, now):
        for r in rows or []:
            if not isinstance(r, dict) or not isinstance(r.get('seq'), int):
                continue
            self.last = r['seq'] if self.last is None else max(self.last, r['seq'])
            d = r.get('data') if isinstance(r.get('data'), dict) else {}
            if r.get('kind') == 'settle' and d.get('sku'):
                amt = d.get('amount')
                amt = amt if isinstance(amt, int) and not isinstance(amt, bool) and amt > 0 else None
                try:
                    self.rows[r['seq']] = (_sec(r.get('ts')), d['sku'], str(d.get('grade') or ''), amt)
                except (TypeError, ValueError):
                    continue                       # one odd row is skipped, not the menu
        self.rows = {k: v for k, v in self.rows.items() if now - v[0] < SETTLE_TTL}   # rows newer than now stay
        self.at = now

    def _recent(self, span):
        return [v for v in self.rows.values() if self.at is None or self.at - v[0] < span]

    def count(self, sku):
        return sum(1 for v in self._recent(SETTLE_SPAN) if v[1] == sku)

    def median_n(self, sku, grade, span=SETTLE_SPAN, min_n=MIN_SETTLES):
        """(median or None, count) of settle amounts of this SKU and grade over the last span seconds."""
        a = [v[3] for v in self._recent(span) if v[1] == sku and v[2] == grade and v[3]]
        return (int(statistics.median(a)) if a and len(a) >= min_n else None), len(a)

    def median(self, sku, grade, span=SETTLE_SPAN):
        """Median settle amount of this SKU and grade over the last span seconds (at most SETTLE_TTL kept), None
        under MIN_SETTLES settles."""
        med, _ = self.median_n(sku, grade, span=span, min_n=MIN_SETTLES)
        return med


# --- shared clearance block (떨이, 대표님 11/26 19:05; same text in private_checkout, check_item_inventory, write_shop_card, refresh_full_card, ops/forum_menu.py; ops/test_clearance_block.py)
# r = hours left / min(the item's whole shelf life, 48 h) (shelf life: catalog shelf_hours by category, the
# certificate's span when unknown; 48 h so a 30-day item with days left is not marked down).
# r > 0.5: not on clearance. 0.25 < r <= 0.5: price = base x (0.5 + r), never under cost + fees (no loss).
# r <= 0.25: the same price, and the floor drops with time: ceil((cost x r / 0.25 + 205 + 210) / 0.99), 420 at the end,
# so a unit that would be thrown away (0 credits) still sells for more than its fee. Water is never on clearance.
CLEAR_HALF, CLEAR_LOSS, CLEAR_SPAN = 0.5, 0.25, 48
CLEAR_GAS, CLEAR_FEE = 205, 210
CLEAR_WATER = ('생수', '샘물', '삼다수', '먹는물', '아이시스', '백산수', '에비앙', '워터', 'water', 'Water')
CLEAR_WATER_SKU = ('G00b8acf0',)
CLEAR_SHELF = {                     # catalog shelf_hours by food category (식품> dropped), /api/catalog 11/26 19:30
    '건강용품/다이어트/건강기능>다이어트식품/장건강': 720, '건강용품/다이어트/건강기능>비타민/미네랄/영양제': 720, '건강용품/다이어트/건강기능>전통건강식품': 720,
    '건강용품/다이어트/건강기능>헬스보조식품': 720, '계란/유제품>계란': 96, '계란/유제품>버터': 96, '계란/유제품>요거트': 96, '계란/유제품>우유/두유': 96,
    '계란/유제품>치즈': 96, '기타 가공식품>과자': 720, '기타 가공식품>국수/파스타/누들': 720, '기타 가공식품>기능성 가공식품': 720, '기타 가공식품>기타 가공식품': 720,
    '기타 가공식품>꿀/잼': 720, '기타 가공식품>디저트': 48, '기타 가공식품>샌드위치': 720, '기타 가공식품>생식/선식': 720, '기타 가공식품>스프': 720,
    '기타 가공식품>영유아 식음료': 720, '기타 가공식품>통조림캔': 720, '기타 가공식품>한과/떡': 48, '김치/반찬/즉석요리>김치': 168, '김치/반찬/즉석요리>반찬/젓갈': 168,
    '김치/반찬/즉석요리>즉석조리식품': 24, '김치/반찬/즉석요리>찌개/탕류/장류': 720, '빵/제과>베이킹 용품/재료': 720, '빵/제과>비스켓/쿠키': 720, '빵/제과>빵': 48,
    '빵/제과>케이크/파이': 48, '시리얼/곡물/콩류>가공 시리얼 제품': 720, '시리얼/곡물/콩류>곡물': 720, '시리얼/곡물/콩류>시리얼/곡물/콩류세트': 720,
    '시리얼/곡물/콩류>씨리얼/밀가루': 720, '식용류/지방유지류>오일': 720, '식품선물세트>식품선물세트': 720, '야채/과일>기타 채소/과일': 168,
    '야채/과일>신선과일(부패주의)': 48, '야채/과일>신선야채(부패주의)': 48, '양념/조미료/소스>소스/양념/조미료': 720, '양념/조미료/소스>식초/요리용 와인': 720,
    '양념/조미료/소스>허브/향신료': 720, '육류>가공/조리 육류': 720, '육류>기타 육류': 720, '육류>신선육류': 24, '음료>주스/코코아/생수': 720, '음료>커피/차': 720,
    '조리/가공 과일/야채/견과류>조리/가공 견과류': 720, '조리/가공 과일/야채/견과류>조리/가공 과일': 720, '조리/가공 과일/야채/견과류>조리/가공 야채': 168,
    '초콜릿/캔디/시럽>시럽': 720, '초콜릿/캔디/시럽>초콜릿/캔디/젤리': 720, '해산물>가공/조리 생선': 720, '해산물>가공/조리 오징어/문어류': 720,
    '해산물>가공/조리 해조류': 720, '해산물>기타 해산물': 720, '해산물>신선 오징어/문어류': 24, '해산물>신선생선': 24, '해산물>신선조개류/갑각류': 24,
    '해산물>신선해조류': 24,
}


def _clear_num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e15 else None


def clear_water(u):
    name = str(u.get('name') or '')
    return u.get('sku') in CLEAR_WATER_SKU or any(w in name for w in CLEAR_WATER)


def clear_ratio(u, now):
    """(hours left, r) for a food unit still good; None for goods, water, a unit without a date or past it."""
    if not isinstance(u, dict) or u.get('kind') not in (None, 'food') or clear_water(u):
        return None
    e = _clear_num(u.get('expires_at'))
    if e is None or e <= now:
        return None
    left = (e - now) / 3600
    cat = str(u.get('category') or '')
    shelf = CLEAR_SHELF.get(cat[3:] if cat.startswith('식품>') else cat)
    if not shelf:
        c = u.get('cert') if isinstance(u.get('cert'), dict) else {}
        c = c.get('cert') if isinstance(c.get('cert'), dict) else c
        s = _clear_num(c.get('supplied_at')) or _clear_num(u.get('supplied_at'))
        shelf = (e - s) / 3600 if s is not None and s < e else None
    if not shelf:
        return None
    return left, min(1.0, left / min(shelf, CLEAR_SPAN))


def clearance(u, base, now):
    """None, or {'price', 'floor', 'hours_left', 'r', 'loss'} for a unit on clearance. base: the unit's usual price
    (the shown price; 0.6 x list price when there is none)."""
    lr = clear_ratio(u, now)
    if lr is None or lr[1] > CLEAR_HALF:
        return None
    left, r = lr
    cost = _clear_num(u.get('cost'))
    if cost is None or cost < 0:                       # no number to price from (review M1): not on clearance
        return None
    share = min(1.0, r / CLEAR_LOSS)
    floor = math.ceil((cost * share + CLEAR_GAS + CLEAR_FEE) / 0.99)
    b = _clear_num(base) or round(0.6 * (_clear_num(u.get('list_price')) or 0))
    price = max(floor, min(int(b), int(round(b * (0.5 + r), -1))))   # never above the usual price (review M2)
    return {'price': price, 'floor': floor, 'hours_left': round(left, 1), 'r': round(r, 3),
            'loss': price < math.ceil((cost + CLEAR_GAS + CLEAR_FEE) / 0.99)}
# --- end shared clearance block


def clear_item(inv, sku, shown, now, qb=None, quotes=None):
    """(hours left, grade, clearance) of this SKU's soonest unit on clearance with at least SHORT hours left, else of
    its soonest unit on clearance; None when none is (shared block). Each unit keeps its own clearance price."""
    best = None
    for u in inv.get('units') or []:
        if not (isinstance(u, dict) and u.get('sku') == sku):
            continue
        g = str(u.get('grade') or '?')
        try:
            cl = clearance(u, shown.get(g), now)
            if cl and qb and 'cash_clear' in qb and 'unit_cash' in qb:   # never over the cash-out price (r2 I-N1)
                cl = qb['cash_clear'](cl, shown.get(g), qb['unit_cash'](quotes or {}, u, now))
        except Exception:
            cl = None
        if cl and (best is None or (cl['hours_left'] < SHORT, cl['hours_left']) < (best[0] < SHORT, best[0])):
            unit = u.get('unit') if isinstance(u.get('unit'), str) else None
            best = (cl['hours_left'], g, dict(cl, until=float(u['expires_at']), unit=unit))
    return best


def fixed(name, sku=None):
    """Water keeps the price it has: by SKU, or by any water word in the name (also inside brackets)."""
    return sku in FIXED_SKU or any(w in str(name or '') for w in FIXED_PRICE)


CASH_SHARE = 0.4       # cash-out (현금화, 11/27; 0.7 -> 0.4 메인 15:2x): the median has to be at least this share of the floor
CASH_SPAN2 = 48 * 3600  # no 24 h median: the same grade's 48 h median (MIN_SETTLES or more) stands in (cash-out only)


def cash_price(qb, med, left, cmin):
    """The cash-out price for a median and hours left: median x the quote block's cash_step for those hours (over 24 h
    0.95, 12-24 h 0.90, 6-12 h 0.80, 3-6 h 0.60, under 3 h 0.45), down to 10 credits, never under cmin."""
    return max(int(cmin), int(med * qb['cash_step'](left)) // 10 * 10)


def latest_cash(inv, sku, grade, now, hours):
    """Exact hours left of this SKU and grade's longest-dated unit with 0 < left <= hours, None when none: the grade's
    cash-out quote is priced for it (the dearest one), each shorter unit gets its own lower floor from unit_cash
    (review r4-price I-1)."""
    best = None
    for u in inv.get('units') or []:
        if isinstance(u, dict) and u.get('sku') == sku and str(u.get('grade') or '?') == grade:
            e = u.get('expires_at')
            if isinstance(e, (int, float)) and not isinstance(e, bool) and 0 < e - now <= hours * 3600:
                best = max(best or 0, (e - now) / 3600)
    return best
CASH_OFF = 'logs/cashout.off'    # this file in the round folder turns cash-out off: the next post takes it all back
AGE_OFF = 'logs/agecash.off'          # rank-max 12/02 lever 1: age cash-out off (the next post takes it back)
AGE_BELOW_ON = 'logs/agecash-below.on'     # fix-v2 (review-merge-1202 I2): below cost only with this file (대표님 opt-in);
                                           # no file, or a check that fails: every step stops at break-even
AGE_SOLD_H = 48                       # a SKU we sold in this many hours is not on age cash-out


def age_state(shop_dir, sales, now):
    """{'on', 'below', 'sold'[, 'c_last']}: the agecash.off / agecash-below.on files of the round folder and the SKUs of our own sales (logs/sales.jsonl
    rows) in the last AGE_SOLD_H hours."""
    sold = {r.get('sku') for r in sales or [] if isinstance(r, dict) and r.get('sku')
            and isinstance(r.get('ts'), (int, float)) and not isinstance(r.get('ts'), bool)
            and 0 <= now - r['ts'] < AGE_SOLD_H * 3600}
    d = Path(shop_dir)
    try:
        on = not (d / AGE_OFF).exists()
    except OSError:                                    # can't read the off switch: no age cash-out (taken back)
        on = False
    try:
        below = (d / AGE_BELOW_ON).exists() is True
    except OSError:                                    # can't read the opt-in: break-even (review-merge-1202 I2)
        below = False
    out = {'on': on, 'below': below, 'sold': sold}
    if sales:                                          # 12/09: None/[] (not read, emptied): no 'c_last', no C step (r1 I3)
        c_last = {}                                    # sku -> our grade C sales since C_IDLE_EPOCH (ts, ascending)
        for r in sales:
            if isinstance(r, dict) and r.get('sku') and r.get('grade') == 'C' and not r.get('corrects') \
                    and isinstance(r.get('amount'), (int, float)) and not isinstance(r.get('amount'), bool) \
                    and r['amount'] > 0 and isinstance(r.get('ts'), (int, float)) \
                    and not isinstance(r.get('ts'), bool) and r['ts'] == r['ts'] and C_IDLE_EPOCH < r['ts'] <= now:
                c_last.setdefault(r['sku'], []).append(float(r['ts']))   # every C sale since the epoch (r3 I1)
        out['c_last'] = {k: sorted(v) for k, v in c_last.items()}
    return out


def _c_idle_steps(idle_h):
    if idle_h < C_IDLE_START_H:
        return 0
    return min(len(C_IDLE_SHARES) - 1, 1 + int((idle_h - C_IDLE_START_H) // C_IDLE_STEP_H))


def c_idle_step(age, sku, now):
    """Index into C_IDLE_SHARES for this SKU's C cap, replaying all our C sales after C_IDLE_EPOCH: from the epoch
    the step is _c_idle_steps(hours idle); a sale sets it to (its step - 1) and from that sale it goes down one step
    every C_IDLE_STEP_H (never under the plain idle step). 0 when the sales were not read (age None or no 'c_last')."""
    c_last = age.get('c_last') if isinstance(age, dict) else None
    if not isinstance(c_last, dict):
        return 0
    top = len(C_IDLE_SHARES) - 1
    anchor, base = C_IDLE_EPOCH, None          # base None: the plain idle ladder from anchor

    def at(t):
        idle = max(0.0, (t - anchor) / 3600)
        plain = _c_idle_steps(idle)
        return plain if base is None else min(top, max(plain, base + int(idle // C_IDLE_STEP_H)))
    for t in sorted(x for x in (c_last.get(sku) or []) if x > C_IDLE_EPOCH and x <= now):
        lifted = max(0, at(t) - 1)
        anchor, base = t, (lifted if lifted > 0 else None)
    return at(now)


HIGH_GOODS_MIN = 50000
HIGH_GOODS_BRANDS = ('삼성', 'LG', '위니아', '캐리어', '다이슨', '필립스', '쿠쿠', '쿠첸', '코웨이', 'SK매직', '샤오미', '로보락')
GOODS_WARRANTY_HOURS = 72
_FREE_INSTALL_RE = re.compile(r'(?<!비)무료설치(?!\s*(?:불가|제외|별도|없음|안됨|미지원|X|x))')
_LUGGAGE_WORDS = ('여행', '기내', '수하물', '트렁크', '가방')


def _has_brand(text, brand):
    pre = r'(?<![A-Za-z0-9])' if brand[0].isascii() and brand[0].isalnum() else ''
    suf = r'(?![A-Za-z0-9])' if brand[-1].isascii() and brand[-1].isalnum() else ''
    return bool(re.search(pre + re.escape(brand) + suf + r'(?!.{0,12}호환)', text))


def high_goods_label(base, units, max_price, other_labels=None):
    """(is_high_goods, label) matching write_shop_card/refresh_full_card for kind=='goods' priced >= HIGH_GOODS_MIN."""
    if not (isinstance(max_price, (int, float)) and not isinstance(max_price, bool)
            and max_price >= HIGH_GOODS_MIN
            and any(isinstance(u, dict) and u.get('kind') == 'goods' for u in units)):
        return False, base
    raw = ' '.join(str(u.get('name') or '') for u in units if isinstance(u, dict))
    if any(_has_brand(base, b) for b in HIGH_GOODS_BRANDS):
        brand = ''
    else:
        brand = next((b for b in HIGH_GOODS_BRANDS if _has_brand(raw, b)
                      and not (b == '캐리어' and any(w in raw for w in _LUGGAGE_WORDS))), '')
    label = f'{brand} {base}' if brand else base
    if other_labels and label in other_labels:
        label = base
    tags = []
    if _FREE_INSTALL_RE.search(raw):
        tags.append('무료설치')
    tags.append(f'{GOODS_WARRANTY_HOURS}시간 보증')
    return True, f"{label}({'·'.join(tags)})"


GOODS_HIGH_LIST = 80000
GOODS_AGE_STEPS = ((36, 0.68), (24, 0.70), (12, 0.72), (0, 0.74))   # 12/07 cand3: step down to flat list-share instead of escalating with sunk storage
GOODS_BC_SHARE = 0.65                                               # >=24h grade B/C liquidation target (never under goods_liq_floor)
GOODS_URGENT_A_STEPS = ((44, 0.60), (40, 0.63))                     # 12/07 18:10: pre-48h urgent liquidation when logs/agecash-below.on is active
GOODS_URGENT_BC_STEPS = ((72, 0.45), (48, 0.55), (40, 0.60))        # 12/07 18:10: post-48h B/C stays strictly below Grade A when below.on is active


def goods_target(qb, inv, sku, grade, now, floor_p, lower=(), below=False):
    """Target price for non-food goods:
    - Any goods >= GOODS_LIQ_H (24h): flat sunk-storage-free liquidation floored at goods_liq_floor; when below is True
      (logs/agecash-below.on) and held >=40h, steps down smoothly (A: 63%->60%, B/C: 60%->55%->45%) with below=True.
    - High-ticket goods (>= GOODS_HIGH_LIST) Grade A (<24h): 74% list (0-12h) -> 72% list (12-24h), >= floor_p."""
    if grade not in ('A', 'B', 'C') or 'age_hours' not in qb:
        return None
    units = [u for u in inv.get('units') or []
             if isinstance(u, dict) and u.get('sku') == sku and str(u.get('grade') or '?') == grade
             and u.get('kind') == 'goods' and _unit_live(u, now)]
    if not units:
        return None
    lps = [_finite_num(u.get('list_price')) for u in units]
    lps = [x for x in lps if x is not None and x > 0]
    if not lps:
        return None
    lp = max(lps)
    ages = [qb['age_hours'](u, now) for u in units]
    age_h = max((a for a in ages if a is not None), default=0)
    liq_h = qb.get('GOODS_LIQ_H', 24)
    if age_h >= liq_h and 'GOODSCASH_BY' in qb and 'goods_liq_floor' in qb:
        below_steps = qb.get('GOODS_BELOW_STEPS')
        min_below_h = min((t for t, _ in below_steps), default=40) if below_steps else None
        below_active = (below is True) and (min_below_h is not None) and (age_h >= min_below_h)
        if below_active:
            liq_fs = [qb['goods_liq_floor'](u, now, True) for u in units]
        else:
            liq_fs = [qb['goods_liq_floor'](u, now) for u in units]
        liq_fs = [f for f in liq_fs if f is not None]
        if liq_fs:
            liq_f = max(liq_fs)
            if below_active:
                if grade == 'A':
                    share = next((sh for cut, sh in GOODS_URGENT_A_STEPS if age_h >= cut), 0.63)
                else:
                    share = next((sh for cut, sh in GOODS_URGENT_BC_STEPS if age_h >= cut), GOODS_BC_SHARE)
            elif grade == 'A':
                share = next((sh for cut, sh in GOODS_AGE_STEPS if age_h >= cut), 0.70)
            else:
                share = GOODS_BC_SHARE
            step_unit = 100 if lp >= GOODS_HIGH_LIST else 10
            raw = int(lp * share) // step_unit * step_unit
            low_q = [p for p in (lower or ()) if p]
            target = max([liq_f, raw] + low_q)
            if target < int(floor_p):
                out = {'price': target, 'floor': liq_f, 'by': qb['GOODSCASH_BY']}
                if below_active:
                    out['below'] = True
                return out
            return target
    if grade != 'A' or lp < GOODS_HIGH_LIST:
        return None
    for cut, share in GOODS_AGE_STEPS:
        if age_h >= cut:
            return max(int(floor_p), int(lp * share) // 100 * 100)
    return max(int(floor_p), int(lp * 0.74) // 100 * 100)


def age_target(qb, inv, sku, grade, now, age, lower):
    """(price, below) of the age cash-out quote for this SKU and grade, None when no unit of it is on it: the dearest
    step of its units held over AGE_H (each unit sells at its own step, the quote block's unit_cash), never under a
    lower grade's quote."""
    if not age or not age.get('on') or 'age_floor' not in qb or sku in (age.get('sold') or ()):
        return None
    below = age.get('below') is True
    fs = [qb['age_floor'](u, now, below) for u in inv.get('units') or []
          if isinstance(u, dict) and u.get('sku') == sku and str(u.get('grade') or '?') == grade]
    fs = [f for f in fs if f is not None]
    if not fs:
        return None
    return max([max(fs)] + [p for p in lower if p]), below


def cash_on(qb, off=None):
    """The quote block has every cash-out name (a stale forged block has none; review M5) and the off file is absent."""
    names = all(k in qb for k in ('CASHOUT_MIN', 'CASHOUT_BY', 'CASH_HOURS', 'quote_floor', 'unit_cash', 'cash_step'))
    return names and not (off and os.path.exists(off))


# --- 주력품 (12/1 benchmark-1201 3-1·4절; 브리프 C·D). The market's top 12 SKUs are 77% of its sales; the top shops lead
# with them and price them by the list price (jiseokkk 쌀 5kg 17,900 = 86% of list, 33-45 a day), we priced them at the
# market median (64%). C: an A·B grade of a CORE_PRICE kind is quoted at the list price x CORE_STEPS[step] (never under
# its floor); the step goes up after CORE_MOVE sales at it and down after CORE_MOVE noes (a checkout issued at it and not
# paid within CORE_MISS_AFTER: a no or no answer). D: those kinds lead the forum post; a clearance line is its last one.
CORE_TIER0 = ('쌀', '계란', '배추김치', '총각김치', '김치', '취나물', '둥굴레차', '고등어', '시금치', '부추', '쌈채소', '실큰두부',
              '두부', '삼겹살', '단팥빵')
CORE_WORDS = CORE_TIER0 + ('그릭요거트', '우유', '두유', '가자미', '칼국수', '사과', '크리넥스', '콩나물', '냉장고', '건조기', '청소기', 'TV')
CORE_PRICE_WORDS = ('쌀', '계란', '배추김치', '총각김치', '김치', '취나물',
                    '삼겹살', '그릭요거트', '우유', '두유', '칼국수', '크리넥스',
                    '단팥빵', '실큰두부', '두부', '콩나물')
CORE_STEPS = (0.70, 0.75, 0.80, 0.85, 0.90)
CORE_A_STEPS = (0.75, 0.80, 0.85, 0.90, 0.95)
CORE_MED_STEPS = (1.00, 1.03, 1.06, 1.09, 1.12)   # 12/06 rankmax: cap core A/B by live 24h grade median * step
CORE_SHORT_SPANS = (3 * 3600, 6 * 3600)           # 12/07 cand3: short windows (3h -> 6h) for downward tracking
CORE_SHORT_MIN_N = 5                              # require >=5 settles in short window (ignore <5 outliers)
CORE_OVERSTOCK_HELD = 8                           # total live units threshold to activate short-window downward cap
CORE_OVERSTOCK_AB = 6                             # live A+B units threshold to activate short-window downward cap
CORE_GRADES = ('A', 'B')
CORE_FILE = 'core-price.json'      # logs/: {sku: {'step', 'since'}}
CORE_MISS_AFTER = 1800
CORE_IDLE_DOWN = 2 * 3600          # 12/06 rankmax: step down 1 notch after 2h with held A/B stock, no pending checkout, and no sale
CORE_MOVE = 2
CORE_TAIL = 2 << 20                # bytes of checkouts.jsonl / sales.jsonl read for the step
# 12/07 rank1: Top 12 core staples prioritized in forum top-4 slots and aligned to Top 1~2 competitive bands
CORE_PRIORITY_SKUS = (
    'G08f8a849',  # 새청무 쌀 5kg
    'G0746760c',  # 동서 둥굴레차 50T
    'G78043c87',  # 단팥빵 90g×6
    'G159be1f8',  # 취나물
    'Gab7c8b3d',  # 계란 20구
    'Gee21123c',  # 포기김치 2kg
    'G6e208aec',  # 삼겹살 500g
    'G00c60e91',  # 코나 커피 12입
    'G00b8acf0',  # 생수 2L×6
    'G02f9f99c',  # 총각김치 2kg
    'Ge0830546',  # 흰우유 200mL×24
    'Ge7c7a1f6',  # 크리넥스 24롤
)
CORE_SKU_CAPS = {
    'G08f8a849': (0.86, 0.82),   # 새청무 쌀 5kg: A<=17,970 / B<=17,130
    'Gab7c8b3d': (0.78, 0.68),   # 계란 20구: A<=10,060 / B<=8,770
    'G0746760c': (0.88, 0.78),   # 둥굴레차 50T: A<=4,030 / B<=3,570
    'G78043c87': (0.88, 0.72),   # 단팥빵 6입: A<=9,590 / B<=7,840
    'G159be1f8': (0.84, 0.74),   # 취나물: A<=3,310 / B<=2,920
    'Gee21123c': (0.80, 0.72),   # 포기김치 2kg: A<=10,560 / B<=9,510
    'G02f9f99c': (0.76, 0.66),   # 총각김치 2kg: A<=11,020 / B<=9,570
    'G6e208aec': (0.82, 0.74),   # 삼겹살 500g: A<=12,300 / B<=11,100
    'Ge7c7a1f6': (0.78, 0.72),   # 크리넥스 24롤: A<=20,670 / B<=19,080
}
CORE_C_THRIFT_SHARE = 0.58
CORE_C_THRIFT_MIN_UNITS = 3
CORE_C_THRIFT_MIN_LEFT_H = 24
# 12/09 00:10 owner (쌀5kg C 적체): our C units of a thrift SKU come in mixed supply lots with 1.6-12.5 days left
# (median ~6), while the market's C rice that sells (16 of 27 a day, one shop) has ~13 days left at 12,500; ours sat at
# the flat 12,120 cap with 0 C sales in 24 h while 18 C came in. When we hold C_IDLE_MIN_UNITS or more live C units of
# a thrift SKU (a pile, not the 3 kimchi C that sell every ~4 h; review r1 I1), the C cap steps down by hours idle
# since our last C sale (or since C_IDLE_EPOCH, the deploy, so the first post does not jump to the last step; I2):
# C_IDLE_START_H idle -> step 1, then one more step every C_IDLE_STEP_H. A C sale takes it up one step only (the
# step at that sale minus 1), and from there it goes down one step every C_IDLE_STEP_H again (r2 I1: not the whole
# 4 h + 3 h ladder from the cap); each later sale lifts one more step. Sales not read: no step (I3).
# Never under the grade's floor (cheapest C unit's profit floor; private_checkout keeps each unit's own floor). Units
# on clearance (<24 h left) take this lower shown price as their base, by the clearance design (break-even floor
# for r > 0.25, a falling floor after: an expiring unit is worth 0; review r1 I4, kept as intended). Price only.
C_IDLE_MIN_UNITS = 8
C_IDLE_START_H = 4
C_IDLE_STEP_H = 3
C_IDLE_SHARES = (1.00, 0.93, 0.86, 0.79, 0.72, 0.65)
C_IDLE_EPOCH = 1796749200          # 2026-12-09 02:00 KST: idle counts from here at the latest
CORE_C_CAPS = {
    'G08f8a849': 0.58,           # 새청무 쌀 5kg C <= 12,120 (undercuts Daintlab 12,500)
    'Gee21123c': 0.58,           # 포기김치 2kg C <= 7,660
    'G02f9f99c': 0.48,           # 총각김치 2kg C <= 6,960
}
ENDGAME_FILE = 'logs/endgame-mode.json'
ENDGAME_STAGES = ('off', 't36', 't24', 't6')


def load_endgame_stage(shop_dir):
    """Read optional operator flag logs/endgame-mode.json (no hardcoded end timestamp; absent = 'off')."""
    try:
        with open(Path(shop_dir) / ENDGAME_FILE, encoding='utf-8') as f:
            data = json.load(f)
        st = str(data.get('stage') or '').strip().lower() if isinstance(data, dict) else 'off'
        return st if st in ENDGAME_STAGES else 'off'
    except (OSError, ValueError, TypeError):
        return 'off'


def core_kind(name):
    w = dn_word(name or '')
    return w if w in CORE_WORDS else None


def core_price_kind(name):
    w = dn_word(name or '')
    return w if w in CORE_PRICE_WORDS else None


def _finite_num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _unit_supplied_at(u):
    if not isinstance(u, dict):
        return None
    outer = u.get('cert') if isinstance(u.get('cert'), dict) else {}
    inner = outer.get('cert') if isinstance(outer.get('cert'), dict) else {}
    for s in (inner.get('supplied_at'), outer.get('supplied_at'), u.get('supplied_at')):
        n = _finite_num(s)
        if n is not None and n > 0:
            return n
    return None


def _unit_live(u, now):
    exp = _finite_num(u.get('expires_at'))
    return exp is None or exp <= 0 or exp > now


def core_steps(state, inv, issued, settled, now):
    """Move each held CORE_PRICE SKU's step (pure; returns [(sku, old, new, sold, missed)] of the moves). issued: rows
    {'order', 'sku', 'grade', 'ts'} of checkouts we issued; settled: the orders paid."""
    moves = []
    now_f = _finite_num(now)
    held = set()
    held_ab_units = {}
    for u in inv.get('units') or []:
        if not isinstance(u, dict) or not u.get('sku') or not core_price_kind(u.get('name')):
            continue
        sku = u['sku']
        held.add(sku)
        if u.get('grade') in CORE_GRADES and (now_f is None or _unit_live(u, now_f)):
            held_ab_units.setdefault(sku, []).append(u)
    for sku in sorted(held):
        st = state.get(sku) if isinstance(state.get(sku), dict) else None
        if st is None or type(st.get('step')) is not int or not 0 <= st['step'] < len(CORE_STEPS):
            st = state[sku] = {'step': 0, 'since': now}
        since_num = _finite_num(st.get('since'))
        if (since_num is None or since_num <= 0) and now_f is not None and now_f > 0:
            st['since'] = now
            since_num = now_f
        since_filter = since_num if since_num is not None else 0.0
        mine = []
        for r in issued:
            if not isinstance(r, dict) or r.get('sku') != sku or r.get('grade') not in CORE_GRADES:
                continue
            ts = _finite_num(r.get('ts'))
            if ts is not None and ts >= since_filter:
                mine.append((r, ts))
        sold = sum(1 for r, _ in mine if r.get('order') in settled)
        missed = sum(1 for r, ts in mine if r.get('order') not in settled and now_f is not None and now_f - ts >= CORE_MISS_AFTER)
        pending = sum(1 for r, ts in mine if r.get('order') not in settled and (now_f is None or now_f - ts < CORE_MISS_AFTER))
        old = st['step']
        if missed >= CORE_MOVE:
            new = max(0, old - 1)
        elif sold >= CORE_MOVE:
            new = min(len(CORE_STEPS) - 1, old + 1)
        elif old > 0 and pending == 0 and sku in held_ab_units and since_num is not None and since_num > 0 and now_f is not None:
            anchor = max([since_num] + [ts for r, ts in mine if r.get('order') in settled])
            ab_units = held_ab_units[sku]
            supplied = [s for s in (_unit_supplied_at(u) for u in ab_units) if s is not None]
            if supplied:
                anchor = max(anchor, min(supplied))
            new = old - 1 if now_f - anchor >= CORE_IDLE_DOWN else old
        else:
            new = old
        if new == old:                               # no move; at min or max step already the count starts again
            if missed >= CORE_MOVE or sold >= CORE_MOVE:
                st['since'] = now
            continue
        st['step'], st['since'] = new, now
        moves.append((sku, old, st['step'], sold, missed))
    return moves


def core_prices(state, inv):
    """{sku: list price x its step's share} for the held CORE_PRICE SKUs with a list price."""
    out = {}
    for u in inv.get('units') or []:
        if not isinstance(u, dict) or not u.get('sku') or not core_price_kind(u.get('name')):
            continue
        lp = u.get('list_price')
        if isinstance(lp, bool) or not isinstance(lp, (int, float)) or not math.isfinite(lp) or lp <= 0:
            continue
        st = state.get(u['sku']) if isinstance(state.get(u['sku']), dict) else {}
        k = st.get('step') if type(st.get('step')) is int and 0 <= st.get('step') < len(CORE_STEPS) else 0
        out[u['sku']] = int(round(lp * CORE_STEPS[k])) // 10 * 10
    return out


def _short_downward_median(settles, sku, grade, med_24):
    """Return short-window (3h, else 6h) median when n >= CORE_SHORT_MIN_N and med_short < med_24; else None."""
    fn = getattr(settles, 'median_n', None)
    if not callable(fn) or med_24 is None:
        return None
    for span in CORE_SHORT_SPANS:
        res = fn(sku, grade, span=span, min_n=CORE_SHORT_MIN_N)
        if not isinstance(res, tuple) or len(res) < 2:
            continue
        med_s, cnt = res[0], res[1]
        if (isinstance(cnt, int) and not isinstance(cnt, bool) and cnt >= CORE_SHORT_MIN_N
                and isinstance(med_s, (int, float)) and not isinstance(med_s, bool)
                and math.isfinite(med_s) and med_s > 0):
            return med_s if med_s < med_24 else None
    return None


def core_grade_prices(state, inv, settles=None, now=None, endgame='off'):
    """{sku: {'A': price, 'B': price}} for held CORE_PRICE SKUs.
    Uses list_price * CORE_A_STEPS[step] / CORE_STEPS[step], and when live 24h market `settles` is supplied,
    caps each grade at live 24h grade median * CORE_MED_STEPS[step]. When step == 0 or SKU is overstocked
    (live held >= CORE_OVERSTOCK_HELD or live A+B >= CORE_OVERSTOCK_AB), additionally tracks short-window
    (3h -> 6h, n >= CORE_SHORT_MIN_N) downward market shifts (med_short < med_24). Always keeps A >= B;
    hard floor and C <= B <= A are enforced in requote_plan."""
    out = {}
    n = min(len(CORE_STEPS), len(CORE_A_STEPS), len(CORE_MED_STEPS))
    eff_now = _finite_num(now)
    if eff_now is None and settles is not None:
        eff_now = _finite_num(getattr(settles, 'at', None))
    held_total, held_ab, sku_lp = {}, {}, {}
    for u in inv.get('units') or []:
        if not isinstance(u, dict) or not u.get('sku') or not core_price_kind(u.get('name')):
            continue
        sku = u['sku']
        if eff_now is None or _unit_live(u, eff_now):
            held_total[sku] = held_total.get(sku, 0) + 1
            if u.get('grade') in CORE_GRADES:
                held_ab[sku] = held_ab.get(sku, 0) + 1
        lp = u.get('list_price')
        if isinstance(lp, bool) or not isinstance(lp, (int, float)) or not math.isfinite(lp) or lp <= 0:
            continue
        sku_lp[sku] = lp
    for sku, lp in sku_lp.items():
        st = state.get(sku) if isinstance(state.get(sku), dict) else {}
        k = st.get('step') if type(st.get('step')) is int and 0 <= st.get('step') < n else 0
        pa = int(round(lp * CORE_A_STEPS[k])) // 10 * 10
        pb = int(round(lp * CORE_STEPS[k])) // 10 * 10
        use_short = (
            k == 0
            or held_total.get(sku, 0) >= CORE_OVERSTOCK_HELD
            or held_ab.get(sku, 0) >= CORE_OVERSTOCK_AB
        )
        if settles is not None:
            med_b = settles.median(sku, 'B')
            if isinstance(med_b, (int, float)) and not isinstance(med_b, bool) and math.isfinite(med_b) and med_b > 0:
                pb = min(pb, max(10, int(round(med_b * CORE_MED_STEPS[k])) // 10 * 10))
                if use_short:
                    ms_b = _short_downward_median(settles, sku, 'B', med_b)
                    if ms_b is not None:
                        pb = min(pb, max(10, int(round(ms_b)) // 10 * 10))
            med_a = settles.median(sku, 'A')
            if isinstance(med_a, (int, float)) and not isinstance(med_a, bool) and math.isfinite(med_a) and med_a > 0:
                pa = min(pa, max(10, int(round(med_a * CORE_MED_STEPS[k])) // 10 * 10))
                if use_short:
                    ms_a = _short_downward_median(settles, sku, 'A', med_a)
                    if ms_a is not None:
                        pa = min(pa, max(10, int(round(ms_a)) // 10 * 10))
        caps = CORE_SKU_CAPS.get(sku)
        if caps:
            pa = min(pa, max(10, int(lp * caps[0]) // 10 * 10))
            pb = min(pb, max(10, int(lp * caps[1]) // 10 * 10))
        if endgame == 't24':
            pa = max(10, int(pa * 0.95) // 10 * 10)
            pb = max(10, int(pb * 0.95) // 10 * 10)
        if pa < pb:
            pa = pb
        out[sku] = {'A': pa, 'B': pb}
    return out


def _num0(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def requote_plan(qb, inv, quotes, settles, now, on=True, core=None, age=None, endgame='off'):
    """{sku: {grade: new price}} for the grades we hold whose quote is missing or above max(floor, 24 h median).
    Cash-out (11/27): when that grade's soonest unit has CASH_HOURS or less left and the 24 h median (none: the
    CASH_SPAN2 one) is under the floor but at least CASH_SHARE of it, the entry is {'price': p, 'floor': p} with p
    cash_price (the median times the step for the hours left of the grade's longest-dated unit with CASH_HOURS or less,
    and base the median, so each shorter unit's own step lowers its floor in unit_cash; a cash-out quote, below cost:
    a unit that expires is 0 credits), never under the quote block's CASHOUT_MIN or a lower grade's quote (review M1), never for water. It is
    rewritten when the median or the step moves either way, and taken back to the old rule ({'price': max(floor,
    24 h median), 'revoke': True}) once its condition is gone or cash-out is off (review I2).
    Only the units with CASH_HOURS or less left sell at it (the quote block's unit_cash; review I1).
    Age cash-out (rank-max 12/02, age: age_state): a grade with units held over AGE_H of a SKU we sold none of in 48 h
    gets {'price': p, 'floor': p, 'by': 'agecash', 'below'} (age_target; before the 주력품 rule), or the cash-out one
    when that is lower. Taken back like a cash-out quote once its condition is gone or it is off."""
    plan, work = {}, dict(quotes)                # work: the quotes as they will be once the plan is written
    cmin = qb['CASHOUT_MIN'] if cash_on(qb) and on else None
    rank = qb['QUOTE_RANK']
    for sku in sorted({u.get('sku') for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku')}):
        st = qb['stock'](inv, sku, now)
        if not st or fixed(st['name'], sku) or sku in qb.get('MARKDOWN', {}):   # markdown: a fixed price (review M3)
            continue
        for g in sorted(st['floors'], key=lambda g: qb['QUOTE_RANK'].index(g) if g in qb['QUOTE_RANK'] else -1):
            med = settles.median(sku, g)
            cmed = med if med is not None or cmin is None else settles.median(sku, g, CASH_SPAN2)   # 48 h stand-in
            have = qb['quote_get'](quotes, sku, g, now)
            fl = int(st['floors'][g])
            ev = int((st.get('even') or st['floors']).get(g, fl))   # break-even: cash-out starts under it, not under the profit floor
            old = qb['quote_floor'](quotes, sku, g, now) if 'quote_floor' in qb else None
            lower = [qb['quote_get'](work, sku, x, now) for x in rank[:rank.index(g)]] if g in rank else []
            ct = None
            top = latest_cash(inv, sku, g, now, qb['CASH_HOURS']) if cmin is not None else None   # exact hours (r4-price2 I-1)
            if cmin is not None and cmed is not None and g in qb.get('CASH_GRADES', rank) \
                    and CASH_SHARE * ev <= cmed < ev and top is not None:
                ct = max([cash_price(qb, cmed, top, cmin)] + [p for p in lower if p])
                if ct >= ev:                         # a lower grade is already at the floor or over it: no cash-out
                    ct = None
            at = age_target(qb, inv, sku, g, now, age, lower)
            if at is not None:                       # rank-max 12/02 lever 1: age cash-out, unless cash-out is lower
                normal = fl if med is None else max(fl, med)
                if at[0] < normal and (ct is None or at[0] <= ct):
                    row = quotes.get(f'{sku}|{g}') or {}
                    fit = qb['quote_fit'](work, sku, g, at[0], at[0], now)
                    if old == at[0] and row.get('by') == qb['AGECASH_BY'] and row.get('below') is at[1] and have == fit:
                        continue                     # already this age cash-out quote
                    plan.setdefault(sku, {})[g] = {'price': at[0], 'floor': at[0], 'by': qb['AGECASH_BY'], 'below': at[1]}
                    work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': qb['AGECASH_BY'], 'floor': at[0], 'below': at[1]}
                    continue
            if ct is not None:                       # expiry cash-out before core (also catches agecash -> cashout fallthrough)
                base = (quotes.get(f'{sku}|{g}') or {}).get('base') if old is not None else None
                fit = qb['quote_fit'](work, sku, g, ct, ct, now)
                if old == ct and base == cmed and (quotes.get(f'{sku}|{g}') or {}).get('by') != qb.get('AGECASH_BY') and have == fit:
                    continue                         # already this cash-out quote
                plan.setdefault(sku, {})[g] = {'price': ct, 'floor': ct, 'base': int(cmed)}
                work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': qb['CASHOUT_BY'], 'floor': ct, 'base': int(cmed)}
                continue
            cv = core.get(sku) if isinstance(core, dict) and g in CORE_GRADES and old is None else None
            lp = cv.get(g) if isinstance(cv, dict) else cv
            if type(lp) is not int or lp <= 0:
                lp = None
            if lp is not None:                       # 주력품 A·B (12/1 C + 12/5 A-step): the list price share, never under the floor
                target = max(fl, lp)
                fit = qb['quote_fit'](work, sku, g, target, fl, now)
                if have is None or fit != have:
                    plan.setdefault(sku, {})[g] = target
                    work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': 'forum_menu'}
                continue
            goods_below = bool(age and age.get('on') and age.get('below') is True)
            gt = goods_target(qb, inv, sku, g, now, fl, lower, below=goods_below)
            if isinstance(gt, dict) and gt.get('by') == qb.get('GOODSCASH_BY'):
                row = quotes.get(f'{sku}|{g}') or {}
                cf = int(gt['floor'])
                gb = gt.get('below') is True
                fit = qb['quote_fit'](work, sku, g, int(gt['price']), cf, now)
                if old == cf and row.get('by') == qb['GOODSCASH_BY'] and (row.get('below') is True) == gb and have == fit:
                    continue
                entry = {'price': int(gt['price']), 'floor': cf, 'by': qb['GOODSCASH_BY']}
                w_entry = {'price': fit, 'ts': now, 'by': qb['GOODSCASH_BY'], 'floor': cf}
                if gb:
                    entry['below'] = True
                    w_entry['below'] = True
                plan.setdefault(sku, {})[g] = entry
                work[f'{sku}|{g}'] = w_entry
                continue
            if isinstance(gt, int):
                fit = qb['quote_fit'](work, sku, g, gt, fl, now)
                if old is not None:
                    plan.setdefault(sku, {})[g] = {'price': gt, 'revoke': True}
                    work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': 'forum_menu'}
                elif have is None or fit != have:
                    plan.setdefault(sku, {})[g] = gt
                    work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': 'forum_menu'}
                continue
            if endgame == 't6' and old is None:
                fit = qb['quote_fit'](work, sku, g, fl, fl, now)
                if have is None or fit != have:
                    plan.setdefault(sku, {})[g] = fl
                    work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': 'forum_menu'}
                continue
            if g == 'C' and old is None:
                c_units = [u for u in inv.get('units') or []
                           if isinstance(u, dict) and u.get('sku') == sku and str(u.get('grade') or '?') == 'C'
                           and u.get('kind') in (None, 'food') and _unit_live(u, now)]
                c_lps = [_finite_num(u.get('list_price')) for u in c_units]
                c_lps = [x for x in c_lps if x is not None and x > 0]
                c_thrift = bool(c_lps) and (
                    sku in CORE_C_CAPS
                    or (sku in CORE_PRIORITY_SKUS and len(c_units) >= CORE_C_THRIFT_MIN_UNITS)
                    or endgame in ('t36', 't24')
                )
                if c_thrift:
                    c_share = CORE_C_CAPS.get(sku, CORE_C_THRIFT_SHARE)
                    if len(c_units) >= C_IDLE_MIN_UNITS:
                        c_share *= C_IDLE_SHARES[c_idle_step(age, sku, now)]
                    c_cap = max(fl, int(max(c_lps) * c_share) // 10 * 10)
                    target = min(max(fl, med), c_cap) if med is not None else c_cap
                    fit = qb['quote_fit'](work, sku, g, target, fl, now)
                    if have is None or fit != have:
                        plan.setdefault(sku, {})[g] = target
                        work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': 'forum_menu'}
                    continue
            if med is None and cmed is None:
                if old is not None:                  # a cash-out quote with no median behind it any more: taken back
                    plan.setdefault(sku, {})[g] = {'price': fl, 'revoke': True}
                    work[f'{sku}|{g}'] = {'price': qb['quote_fit'](work, sku, g, fl, fl, now), 'ts': now, 'by': 'forum_menu'}
                continue
            if old is not None:                      # its condition is gone (sold, longer-dated only, median up, off)
                tgt = fl if med is None else max(fl, med)
                plan.setdefault(sku, {})[g] = {'price': tgt, 'revoke': True}
                work[f'{sku}|{g}'] = {'price': qb['quote_fit'](work, sku, g, tgt, fl, now), 'ts': now, 'by': 'forum_menu'}
                continue
            if med is None:                          # only a 48 h median: the old rule reads the 24 h one alone
                continue
            target = max(int(st['floors'][g]), med)
            if have is not None and have == target:
                continue
            # 11/30 20:4x (margin-2040, 대표님 #14522 "좀 남기자"): a quote under max(floor, median) is raised to it too.
            # The first checkout at the floor became the shown price for 24 h and every later customer got the floor.
            # No quote yet: the menu sets max(floor, market median) and, as quote_set keeps the first quote, that is
            # the price the agent then gives for this grade. It is never below the floor (the hard price floor).
            fit = qb['quote_fit'](work, sku, g, target, int(st['floors'][g]), now)   # what would be stored
            if have is None or fit != have:
                plan.setdefault(sku, {})[g] = target
                work[f'{sku}|{g}'] = {'price': fit, 'ts': now, 'by': 'forum_menu'}
    return plan


def apply_plan(qb, path, inv, plan, now):
    """quote_set's rules (expired quotes dropped, grade order kept by quote_fit), written through a temp file of our
    own: the tools write through quotes.json.tmp, and two writers on one temp name can lose a quote. The file is read
    again right before the write so a quote a tool has just stored is kept."""
    path = str(path)
    try:
        seen = os.stat(path).st_mtime_ns
    except OSError:
        seen = None
    q = qb['quotes_load'](path)
    q = {k: v for k, v in q.items() if isinstance(v, dict) and isinstance(v.get('ts'), (int, float))
         and 0 <= now - v['ts'] < qb['QUOTE_TTL']}
    out = {}
    rank = qb['QUOTE_RANK']
    for sku, prices in plan.items():
        st = qb['stock'](inv, sku, now)
        if not st:
            continue
        for g in sorted(prices, key=lambda g: rank.index(g) if g in rank else -1):
            have = qb['quote_get'](q, sku, g, now)
            v = prices[g]
            if isinstance(v, dict) and v.get('revoke'):   # take a cash-out quote back to the old rule (review I2)
                if qb['quote_floor'](q, sku, g, now) is None:
                    continue                       # a tool re-quoted it meanwhile, or it is gone: nothing to take back
                p = qb['quote_fit'](q, sku, g, int(v['price']), int(st['floors'].get(g, 0)), now)
                q[f'{sku}|{g}'] = {'price': p, 'ts': now, 'by': 'forum_menu'}
                out.setdefault(sku, {})[g] = p
                continue
            if isinstance(v, dict):                # cash-out entry (requote_plan): its own floor, under cost
                cf = int(v['floor'])
                p = qb['quote_fit'](q, sku, g, int(v['price']), cf, now)
                old = qb['quote_floor'](q, sku, g, now)
                if have is not None and old is None and p >= max(have, int(st['floors'].get(g, 0))):
                    continue                       # effective displayed price is already at or under target
                base = int(v['base']) if type(v.get('base')) is int else None
                by = v.get('by') or qb['CASHOUT_BY']   # rank-max 12/02: 'agecash' entries keep their own name
                if old == cf and have == p and q[f'{sku}|{g}'].get('base') == base and q[f'{sku}|{g}'].get('by') == by \
                        and q[f'{sku}|{g}'].get('below') == v.get('below'):
                    continue
                q[f'{sku}|{g}'] = {'price': p, 'ts': now, 'by': by, 'floor': cf}
                if base is not None:
                    q[f'{sku}|{g}']['base'] = base
                if 'below' in v:
                    q[f'{sku}|{g}']['below'] = bool(v['below'])
                out.setdefault(sku, {})[g] = p
                continue
            p = qb['quote_fit'](q, sku, g, int(v), int(st['floors'].get(g, 0)), now)
            if have is not None and p == have:     # already that price (margin-2040: a quote under it is raised)
                continue
            q[f'{sku}|{g}'] = {'price': p, 'ts': now, 'by': 'forum_menu'}
            out.setdefault(sku, {})[g] = p
    try:
        now_seen = os.stat(path).st_mtime_ns
    except OSError:
        now_seen = None
    if now_seen != seen:                           # a tool wrote quotes.json while we read it: try next post.
        # (A write between this stat and os.replace can still be lost; the window is a few ms and no price goes
        # below its floor either way.)
        return {}
    if out:
        tmp = f'{path}.menu.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(q, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, path)
    return out


def build_text(qb, inv, quotes, settles, now, turn, name='노차네 구멍가게(nocha12)', failed=None, posted=None, endgame='off'):
    """(text, [sku]) — the cheapest shown grade of each item we hold, among its A·B (LEAD_GRADES) grades when it has
    one (11/27 18:10), and at most LOW_MAX (1) line per post on clearance or of another grade: what expires within EXPIRING hours first
    (soonest first), then the most units we hold, then the most-sold SKUs on the market; the first two stay, the rest
    rotate with turn so successive posts show different stock. None when nothing has a price. Clearance (떨이, 11/26
19:05): SKUs with a unit on clearance (shared clearance block) come before all of these, soonest first, at the clearance
price of that unit with its hours left, and the post reads '떨이·기한 임박'; water never. A line with under SHORT hours
left (메인 11/27 03:5x) goes after all the others, in the same order among themselves: still in the post, never hidden.
Before all of that, the first LEAD_LONG lines (in that order) with LONG hours or more left, or no date, lead the post
(11/27 06:40): the clearance lines come right after them. Those lead lines are first taken from lines not on clearance
whose grade is in LEAD_GRADES with LEAD_AB hours or more left, or no date (11/27 12:40); only when there are too few does
the LONG rule fill the rest. The header reads '떨이·기한 임박' when the post's first line is on clearance, else '지금 재고'.
posted (a list, optional; 11/27 05fcd1d5): one {'sku', 'grade', 'price', 'unit', 'until'} per line in the text, in text
order. unit and until only for a clearance line (it names one unit's time and price); a grade line's price is that
grade's shown price for every unit of it, so it names no unit (unit, until None). The text and chosen do not change."""
    items = []
    high_goods = []
    thrift_c = []
    seen_hg = set()
    alt = {}                                       # 11/27 18:10 r1 C1: the A·B line of a SKU on clearance, for when its
    live = {}                                      # clearance line is over LOW_MAX
    for sku in sorted({u.get('sku') for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku')}):
        st = qb['stock'](inv, sku, now)
        if st:
            live[sku] = st
    # 대표님 11/27 01:26: the display rules over what is on sale now, before each post. A break is written down
    # (failed) and the item is still shown: the check never hides stock (review I4; no new guard).
    live_units = [u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('sku') in live]
    shown_name, bad = shop_check(live_units)
    for sku, st in live.items():
        if sku in bad and isinstance(failed, dict):
            failed[sku] = {'name': str(st.get('name') or '')[:80], 'shown': shown_name.get(sku), 'why': bad[sku]}
        shown = {g: p for g, p in qb['quote_prices'](quotes, sku, st['floors'], now).items() if p}
        clr = None if fixed(st['name'], sku) else clear_item(inv, sku, shown, now, qb, quotes)
        if clr:                                    # 떨이 11/26 19:05: before everything else, at its clearance price
            left, g, cl = clr
            items.append(((-1, left), (-cl['price'], -st['count']), -settles.count(sku), sku,
                          f"{shown_name[sku]} {g}{cl['price']:,}(~{time.strftime('%H:%M', time.localtime(cl['until']))})",
                          shown_name[sku], left, g, {'price': cl['price'], 'unit': cl.get('unit'), 'until': cl['until']}))
            ab = [k for k in shown if k in LEAD_GRADES]
            if ab:
                g = min(ab, key=lambda k: (shown[k], k))
                left = soonest(inv, sku, g, now)
                cnt = settles.count(sku)
                prio_a = 0 if sku in CORE_PRIORITY_SKUS else 1
                alt[sku] = ((1, 0), (prio_a, -(cnt * shown[g]), -cnt, -shown[g], -st['count']), 0, sku, f"{shown_name[sku]} {g}{shown[g]:,}",
                            shown_name[sku], left, g, {'price': shown[g], 'unit': None, 'until': None})
            continue
        if not shown:
            continue
        ab = [k for k in shown if k in LEAD_GRADES]   # 11/27 18:10: an A·B grade when we hold one, its cheapest
        g = min(ab or shown, key=lambda k: (shown[k], k))
        left = soonest(inv, sku, g, now)
        sku_g_units = [u for u in live_units if u.get('sku') == sku and str(u.get('grade') or '?') == g
                       and (u.get('expires_at') is None or isinstance(u.get('expires_at'), bool)
                            or not isinstance(u.get('expires_at'), (int, float)) or u.get('expires_at') > now)]
        other_labels = {v for k, v in shown_name.items() if k != sku} | seen_hg
        is_hg, hg_label = high_goods_label(shown_name[sku], sku_g_units, shown[g], other_labels)
        if is_hg:                                  # 12/06: pin held high-ticket goods (>=50k) at the very front every turn
            seen_hg.add(hg_label.split('(', 1)[0])
            high_goods.append(((-2, 0), (-shown[g], -st['count']), -settles.count(sku), sku,
                               f"{hg_label} {g}{shown[g]:,}", shown_name[sku], left, g,
                               {'price': shown[g], 'unit': None, 'until': None}))
            continue
        # 12/07 rank1: expose long-shelf core C-grade stock (e.g. G08f8a849 rice C x12) in forum thrift slot
        if shown.get('C'):
            c_units = [u for u in live_units if u.get('sku') == sku and str(u.get('grade') or '?') == 'C'
                       and u.get('kind') in (None, 'food') and _unit_live(u, now)]
            c_left = soonest(inv, sku, 'C', now)
            if c_units and (c_left is None or c_left > CORE_C_THRIFT_MIN_LEFT_H) and (
                (sku in CORE_PRIORITY_SKUS and len(c_units) >= CORE_C_THRIFT_MIN_UNITS)
                or endgame in ('t36', 't24', 't6')
            ):
                thrift_c.append(((1, 0), (0, -(len(c_units) * shown['C']), -len(c_units), -shown['C'], 0), 0, sku,
                                 f"{shown_name[sku]} C{shown['C']:,}({len(c_units)}개)", f"{shown_name[sku]}|C", c_left, 'C',
                                 {'price': shown['C'], 'unit': None, 'until': None}))
        urgent = g not in LEAD_GRADES and left is not None and left <= EXPIRING
        # 12/07 rank1: CORE_PRIORITY_SKUS lead normal A·B stock, ordered by 24h revenue velocity (high_goods pinned separately).
        cnt = settles.count(sku)
        prio_rank = 0 if (g in LEAD_GRADES and sku in CORE_PRIORITY_SKUS) else 1
        items.append(((0, left) if urgent else (1, 0), (prio_rank, -(cnt * shown[g]), -cnt, -shown[g], -st['count']), 0, sku,
                      f"{shown_name[sku]} {g}{shown[g]:,}", shown_name[sku], left, g,
                      {'price': shown[g], 'unit': None, 'until': None}))
    if not items and not high_goods and not thrift_c:
        return None, []
    high_goods.sort()
    thrift_c.sort()
    items.sort()
    short = lambda it: it[6] is not None and it[6] < SHORT
    clear = [it for it in items if it[0][0] == -1]
    items = items[len(clear):]
    # Balance-max 12/05: rotate multiple clearance SKUs across turns (keeping < SHORT after >= SHORT, turn=0 unchanged)
    clear_ok = [it for it in clear if not short(it)]
    clear_short = [it for it in clear if short(it)]
    if len(clear_ok) > 1:
        kc = turn % len(clear_ok)
        clear_ok = clear_ok[kc:] + clear_ok[:kc]
    if len(clear_short) > 1:
        ks = turn % len(clear_short)
        clear_short = clear_short[ks:] + clear_short[:ks]
    clear = clear_ok + clear_short
    core_n = sum(1 for it in items if it[3] in CORE_PRIORITY_SKUS and it[7] in LEAD_GRADES)
    head_n = min(4, core_n) if core_n > 2 else 2
    head, rest = items[:head_n], items[head_n:]
    if rest:
        k = (turn * 3) % len(rest)
        rest = rest[k:] + rest[:k]
    text, chosen, seen = '', [], set()
    room = VIEW - len(f"[{name} {'떨이·기한 임박' if clear else '지금 재고'}]")   # the longer header when it may be used
    order = clear + head + rest                    # 메인 11/27 03:5x: under SHORT hours left goes last, in the same order
    order = [it for it in order if not short(it)] + [it for it in order if short(it)]
    long_ = lambda it: it[6] is None or it[6] >= LONG
    ab = lambda it: it[0][0] != -1 and it[7] in LEAD_GRADES and (it[6] is None or it[6] >= LEAD_AB)
    plain_c = lambda it: it[0][0] != -1 and it[7] not in LEAD_GRADES   # r1 I1: never leads (the slot is the 떨이's)
    lead = []                                      # 11/27 06:40: the first LEAD_LONG long lines (one per name) go first
    for pick in (ab, lambda it: long_(it) and not plain_c(it)):   # 11/27 12:40: A·B 24 h+ not on clearance first
        for it in order:
            if len(lead) < LEAD_LONG and pick(it) and all(x[5] != it[5] for x in lead):
                lead.append(it)
    order = lead + [it for it in order if all(it is not x for x in lead)]
    low = lambda it: it[0][0] == -1 or it[7] not in LEAD_GRADES
    # 12/06: order normal A·B stock by price descending (highest-priced 2 fixed up front, rest rotating in price order),
    # keeping one clearance line reserved at the end (room kept for it), then C lines (LOW_MAX still respected).
    hg_skus = {it[3] for it in high_goods}
    thrift_ids = {id(it) for it in thrift_c}
    normal_ab = [it for it in order if not low(it)]
    clr_list = [it for it in order if it[0][0] == -1]
    low_c = [it for it in order if low(it) and it[0][0] != -1]
    # 12/07 rank1: top-velocity core A·B staples lead positions 0..1, high_goods in slot 2, next core A·B,
    # then 1 long-shelf thrift C slot (e.g. 새청무쌀5kg C12,120(12개)), remaining A·B, clearance, then plain C.
    if endgame == 't6':
        order = normal_ab + high_goods + thrift_c + clr_list + low_c
    else:
        order = normal_ab[:2] + high_goods + normal_ab[2:3] + thrift_c[:1] + normal_ab[3:] + clr_list + low_c
    clr = next((it for it in order if it[0][0] == -1), None)
    keep = len(' · ' + clr[4]) if clr is not None and len(clr[4]) + 1 + len(TAIL) <= room else 0
    lows, clr_added = 0, False
    for it in order:
        is_thrift = id(it) in thrift_ids
        if it[5] in seen or (not is_thrift and it[7] == 'C' and f"{it[5]}|C" in seen):
            continue
        pinned = (it[3] in hg_skus) or is_thrift or (endgame == 't6')
        if not pinned and low(it) and (lows >= LOW_MAX or (lows >= 1 and not (it[6] is not None and it[6] <= LOW_SECOND_H))):
            # 11/27 18:10: C·떨이 one line, the first in this order (rank-max 12/02: a second one only <= 6 h); a SKU
            it = alt.get(it[3]) if it[0][0] == -1 else None   # on clearance then shows its A·B line there (r1 C1)
            if it is None:
                continue
        add = (' ' if not chosen else ' · ') + it[4]
        reserve = 0 if (clr_added or (low(it) and not pinned)) else keep
        if len(text) + len(add) + len(TAIL) + reserve > room:
            continue
        text += add
        chosen.append(it[3])
        seen.add(it[5])
        if it[0][0] == -1:
            clr_added = True
        lows += 0 if pinned else low(it)
        if isinstance(posted, list):
            posted.append(dict(it[8], sku=it[3], grade=it[7]))
    if not chosen:
        return None, []
    first = next(it for it in order if it[3] == chosen[0])   # 11/27 12:40: the header follows the first line (N3: what fits)
    lead = '떨이·기한 임박' if first[0][0] == -1 else '지금 재고'
    return f'[{name} {lead}]' + text + TAIL, chosen


def soonest(inv, sku, grade, now):
    """Hours to the nearest date among our units of this SKU and grade still good; None when none has a date."""
    left = []
    for u in inv.get('units') or []:
        if isinstance(u, dict) and u.get('sku') == sku and str(u.get('grade') or '?') == grade:
            e = u.get('expires_at')
            if isinstance(e, (int, float)) and not isinstance(e, bool) and e > now:
                left.append((e - now) / 3600)
    return round(min(left), 1) if left else None


def window_open(inv):
    r = inv.get('restock') if isinstance(inv.get('restock'), dict) else {}
    return bool(r.get('open'))                    # closed: opens_at/closes_at are the next window's, in the future


def window_noted(shoutout, last_open):
    """True when restock_shoutout has an entry for the window last seen open (or we never saw one open)."""
    if not last_open:
        return True
    if not isinstance(shoutout, dict) or not isinstance(shoutout.get('windows'), dict):
        return False
    w = shoutout['windows'].get(shoutout.get('last_window'))
    ts = w.get('ts') if isinstance(w, dict) and isinstance(w.get('ts'), (int, float)) else 0
    return ts >= last_open - WINDOW_SPAN


def waitlisted_window(shoutout, waitlist):
    """True when the last window has restocked SKUs, no settled restock post, and a waitlisted customer for one of
    them: the one restock post the menu cannot stand in for. Only SKUs and names are read, never contacts."""
    if not isinstance(shoutout, dict) or not isinstance(shoutout.get('windows'), dict):
        return False
    w = shoutout['windows'].get(shoutout.get('last_window'))
    if not isinstance(w, dict) or not isinstance(w.get('skus'), dict) or w.get('posted') not in (None, 'pending'):
        return False
    keys = set(w['skus']) | {str(v.get('name')) for v in w['skus'].values() if isinstance(v, dict) and v.get('name')}
    entries = waitlist.get('entries') if isinstance(waitlist, dict) else None
    return any(isinstance(e, dict) and e.get('sku') in keys for e in entries or [])


def last_window(shoutout):
    if not isinstance(shoutout, dict) or not isinstance(shoutout.get('windows'), dict):
        return None
    w = shoutout['windows'].get(shoutout.get('last_window'))
    return w if isinstance(w, dict) else None


def names_customers(shoutout):
    """True when restock_shoutout picked customers to name in this window's post (its own record, as the post reads)."""
    w = last_window(shoutout)
    skus = w.get('skus') if w else None
    return isinstance(skus, dict) and any(isinstance(v, dict) and isinstance(v.get('names'), dict) and v['names']
                                          for v in skus.values())


def window_age(shoutout, now):
    w = last_window(shoutout)
    ts = w.get('ts') if w and isinstance(w.get('ts'), (int, float)) and not isinstance(w.get('ts'), bool) else None
    return None if ts is None else now - ts


def announce_due(shoutout, now, waitlist=None):
    """restock_shoutout's window state: True while this window has restocked SKUs and no settled restock post, for
    ANNOUNCE_WAIT when that post names customers and ANNOUNCE_GRACE when it names nobody."""
    if not isinstance(shoutout, dict):
        return False
    if isinstance(shoutout.get('paused_until'), (int, float)) and shoutout['paused_until'] > now:
        return False                              # it is not going to post
    w = (shoutout.get('windows') or {}).get(shoutout.get('last_window')) if isinstance(shoutout.get('windows'), dict) else None
    if not isinstance(w, dict) or not w.get('skus') or w.get('posted') not in (None, 'pending'):
        return False
    ts = w.get('ts') if isinstance(w.get('ts'), (int, float)) else 0
    wait = ANNOUNCE_WAIT if names_customers(shoutout) or waitlisted_window(shoutout, waitlist) else ANNOUNCE_GRACE
    return 0 <= now - ts < wait


def _sec(v):
    t = float(v or 0)
    return t / 1000 if t > 1e11 else t            # milliseconds, as restock_shoutout's _ts reads them


def _ts(p):
    try:
        return _sec(p.get('ts'))
    except (TypeError, ValueError, AttributeError):
        return 0.0


def _dis(p):
    try:
        return int(p.get('dislikes') or 0)
    except (TypeError, ValueError):
        return 0


class Menu:
    def __init__(self, shop_dir, market, qb_path, clock=time.time, sleep=time.sleep):
        self.dir, self.market, self.clock, self.sleep = Path(shop_dir), market, clock, sleep
        self.qb = load_quote_block(qb_path)
        self.settles, self.turn, self.last_post, self.last_open = Settles(), 0, 0.0, 0.0
        self.not_before, self.backfilled, self.last_skip = 0.0, False, (None, 0.0)
        self.log = self.dir / 'logs' / 'forum-menu.jsonl'
        self.state = self.dir / 'logs' / 'forum-menu-state.json'
        self.units = self.dir / 'logs' / UNITS_FILE
        self.retry_after = 0.0
        self.recent_disliked_post = 0.0
        try:
            with open(self.state, encoding='utf-8') as f:
                st = json.load(f)
            num = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
            self.last_open = num(st.get('last_open'))
            self.retry_after = num(st.get('retry_after'))
            legacy_seen = st.get('seen') or {}
            old = (_ts(p) for p in legacy_seen.values() if _dis(p)) if isinstance(legacy_seen, dict) else ()
            self.recent_disliked_post = max([num(st.get('recent_disliked_post')), *old])
        except (OSError, ValueError, AttributeError):
            pass

    def save(self):
        try:
            tmp = f'{self.state}.{os.getpid()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'last_open': self.last_open, 'retry_after': self.retry_after,
                           'recent_disliked_post': self.recent_disliked_post}, f)
            os.replace(tmp, self.state)
        except OSError:
            pass

    def save_units(self, ts, post, lines):
        """Add one posted menu's lines to logs/forum-menu-units.json (UNITS_KEEP s and UNITS_MAX posts kept, newest
        last): what check_item_inventory marks as the forum's unit (11/27 05fcd1d5: the post named one C unit, the
        checkout went out on the other). Written through a temp file of our own; a failure never stops the menu."""
        tmp = f'{self.units}.{os.getpid()}.tmp'
        try:
            try:
                with open(self.units, encoding='utf-8') as f:
                    old = json.load(f)
            except (OSError, ValueError, RecursionError):
                old = {}
            posts = old.get('posts') if isinstance(old, dict) and isinstance(old.get('posts'), list) else []
            posts = [p for p in posts if isinstance(p, dict) and isinstance(p.get('ts'), (int, float))
                     and not isinstance(p.get('ts'), bool) and 0 <= ts - p['ts'] < UNITS_KEEP]
            keep = [{k: ln.get(k) for k in ('sku', 'grade', 'price', 'unit', 'until')} for ln in lines if isinstance(ln, dict)]
            posts = (posts + [{'ts': ts, 'post': post, 'lines': keep}])[-UNITS_MAX:]
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'posts': posts}, f, ensure_ascii=False, separators=(',', ':'))
            os.replace(tmp, self.units)
        except (OSError, TypeError, ValueError, RecursionError):
            try:
                os.remove(tmp)
            except OSError:
                pass

    def base(self):
        b = getattr(self.market, 'base', None)
        return b.rstrip('/') if isinstance(b, str) and b.startswith('http') else BASE

    def _http(self, method, path, body=None):
        tok = (getattr(self.market, 'token', None) or {}).get('shop')
        if not tok:
            return 0, None
        req = urllib.request.Request(self.base() + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={'authorization': 'Bearer ' + tok, 'content-type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode() or 'null')
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode() or 'null')
            except ValueError:
                return e.code, None
        except (urllib.error.URLError, OSError, ValueError):
            return 0, None

    def _write(self, row):
        with open(self.log, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def skip(self, why, now):
        r = {'skip': why}
        last_why, at = self.last_skip
        if why != last_why or now - at >= SKIP_LOG:
            self.last_skip = (why, now)
            self._write(dict(r, ts=now, ok=False))
        return r

    def name(self):
        j = getattr(self.market, 'joined', None) or {}
        return (j.get('shop') or ('nocha12',))[0]

    def refresh_settles(self, now):
        """The first call reads about a day back (BACKFILL rows), later calls only what is new."""
        if not self.backfilled:
            st, rows = self._http('GET', '/api/ledger?after=-1')
            if (st != 200 or not isinstance(rows, list) or not rows or not isinstance(rows[-1], dict)
                    or not isinstance(rows[-1].get('seq'), int)):
                return
            after, pages = max(0, rows[-1]['seq'] - BACKFILL), BACKFILL // 500 + 2
        else:
            after, pages = self.settles.last, 3
        for _ in range(pages):
            st, rows = self._http('GET', f'/api/ledger?after={after}')
            if st != 200 or not isinstance(rows, list):
                return
            self.settles.add(rows, self.clock())
            if self.settles.last is None:
                self.settles.last = after          # an empty page still moves us past the backfill start
            self.backfilled = True
            if len(rows) < 500 or self.settles.last is None or self.settles.last <= after:
                return
            after = self.settles.last
            self.sleep(1.1)

    def our_posts(self):
        """Our posts on the page, or None when the forum cannot be read."""
        st, rows = self._http('GET', '/api/forum?role=shop&limit=100')
        if st == 200 and isinstance(rows, dict) and isinstance(rows.get('posts'), list):
            rows = rows['posts']
        if st != 200 or not isinstance(rows, list):
            return None                            # unknown: do not post on a guess
        rows = [p for p in rows if isinstance(p, dict)]
        me = self.name()
        return [p for p in rows if me in (p.get('author'), p.get('owner'))]

    def waitlist(self):
        try:
            with open(self.dir / 'waitlist.json', encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def shoutout(self):
        try:
            with open(self.dir / 'shoutout.json', encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def once(self):
        now = self.clock()
        if (self.dir / 'ops' / 'forum_menu.off').exists():
            return self.skip('off', now)
        st, inv = self._http('GET', '/api/inventory')
        if st != 200 or not isinstance(inv, dict):
            return self.skip(f'inventory {st}', now)
        if window_open(inv):
            if now - self.last_open > 60:
                self.last_open = now
                self.save()                        # a restart right after the window still waits for the restock post
            self.last_open = now
            return self.skip('supply window', now)
        if now - self.last_open < AFTER_WINDOW:
            return self.skip('supply window', now)
        so = self.shoutout()
        if now - self.last_open < AFTER_WINDOW_LONG and not window_noted(so, self.last_open):
            return self.skip('restock post may come', now)   # the agent has not run 'restocked' for it yet
        r = inv.get('restock') if isinstance(inv.get('restock'), dict) else {}
        opens = r.get('opens_at') if isinstance(r.get('opens_at'), (int, float)) else 0
        if 0 < opens - now < SOON:                 # keep the slot free for the window's restock post
            return self.skip('supply window soon', now)
        if now - self.last_post < POST_GAP or now < max(self.not_before, self.retry_after):
            return {'skip': 'gap'}
        if announce_due(so, now, self.waitlist()):
            return self.skip('restock post to come', now)
        posts = self.our_posts()
        if posts is None:
            return self.skip('forum unreadable', now)
        recent = max([self.recent_disliked_post] + [_ts(p) for p in posts if _dis(p) > 0])
        if recent != self.recent_disliked_post:
            self.recent_disliked_post = recent
            self.save()
        # Preserve priority for pending named-customer restock posts under the existing restock policy.
        so = self.shoutout()
        age = window_age(so, now)                  # q8: a post that never comes does not hold the menu for hours
        if 0 <= now - recent < 86400 and age is not None and 0 <= age < ANNOUNCE_WAIT and waitlisted_window(so, self.waitlist()):
            return self.skip('restock post for waitlisted customers goes first', now)
        last = max([_ts(p) for p in posts] + [0.0])
        if now - last < POST_GAP:
            self.last_post = max(self.last_post, last)
            return {'skip': 'gap'}
        self.refresh_settles(now)
        qpath = self.dir / 'logs' / 'quotes.json'
        quotes = self.qb['quotes_load'](str(qpath))
        eg = load_endgame_stage(self.dir)
        core = self.core_update(inv, now, self.settles, endgame=eg)
        age = age_state(self.dir, self._tail_rows('sales.jsonl', fail_none=True), now)   # rank-max 12/02 lever 1; None: not read (12/09 r1 I3)
        plan = requote_plan(self.qb, inv, quotes, self.settles, now, cash_on(self.qb, str(self.dir / CASH_OFF)), core, age, endgame=eg)
        changed = apply_plan(self.qb, qpath, inv, plan, now) if plan else {}
        quotes = self.qb['quotes_load'](str(qpath))
        failed, posted = {}, []
        text, chosen = build_text(self.qb, inv, quotes, self.settles, now, self.turn,
                                  f'노차네 구멍가게({self.name()})', failed, posted, endgame=eg)
        if failed:
            self._write({'ts': now, 'ok': None, 'display_fail': failed})   # 표시 규칙 위반: 적어 두고 글에는 그대로 올림
        if not text:
            return self.skip('no priced stock', now)
        if announce_due(self.shoutout(), self.clock(), self.waitlist()):   # the backfill can take minutes: look again
            return self.skip('restock post to come', now)
        code, body = self._http('POST', '/api/forum', {'text': text})
        received_at = self.clock()
        ok = 200 <= code < 300
        if ok or code == 0:
            self.last_post = received_at                   # a lost answer may still have posted: wait a full gap
        if code == 429:
            wait = body.get('wait') if isinstance(body, dict) else None
            wait = wait if isinstance(wait, (int, float)) and not isinstance(wait, bool) and 0 < wait < 3600 else 60
            self.retry_after = max(self.retry_after, received_at + wait)
            self.save()
        elif code and not ok:
            self.not_before = max(self.not_before, now + 60)   # a refusal is not retried every tick
        if ok:
            self.turn += 1
            self.save_units(received_at, (body.get('id') or body.get('post')) if isinstance(body, dict) else None, posted)
        row = {'ts': now, 'ok': ok, 'status': code, 'text': text, 'skus': chosen, 'requoted': changed,
               'settles_seen': len(self.settles.rows),
               'post': (body.get('id') or body.get('post')) if isinstance(body, dict) else None}
        self._write(row)
        return row

    def _tail_rows(self, name, fail_none=False):
        try:
            with open(self.dir / 'logs' / name, 'rb') as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - CORE_TAIL))
                data = f.read().decode('utf-8', 'replace')
        except OSError:
            return None if fail_none else []
        out = []
        for line in data.splitlines():
            try:
                r = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(r, dict):
                out.append(r)
        return out

    def core_update(self, inv, now, settles=None, endgame='off'):
        """12/1 C + 12/5 A-step + 12/6 med cap: move the core steps from our own checkouts and sales, save them, return
        {sku: {'A': price, 'B': price}}. {} when the step file cannot be written (prices then stay on the median rule)."""
        path = self.dir / 'logs' / CORE_FILE
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
            state = state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            state = {}
        issued = [r for r in self._tail_rows('checkouts.jsonl') if r.get('event') == 'issued']
        settled = {r.get('checkout_order') for r in self._tail_rows('sales.jsonl') if r.get('checkout_order')}
        moves = core_steps(state, inv, issued, settled, now)
        try:
            tmp = f'{path}.{os.getpid()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError:
            return {}
        for sku, old, new, sold, missed in moves:
            ev = {'ts': now, 'core_step': sku, 'from': CORE_STEPS[old], 'to': CORE_STEPS[new],
                  'a_from': CORE_A_STEPS[old], 'a_to': CORE_A_STEPS[new], 'sold': sold, 'missed': missed}
            if new < old and missed < CORE_MOVE:
                ev['reason'] = 'idle'
            self._write(ev)
        return core_grade_prices(state, inv, settles=settles, now=now, endgame=endgame)

    def loop(self, stop):
        stop.wait(60)                              # let the kit finish starting
        while not stop.is_set():
            try:
                self.once()
            except Exception as e:                 # the shop goes on without its menu
                try:
                    self.skip(f'error {type(e).__name__}: {str(e)[:200]}', self.clock())
                except OSError:
                    pass
            stop.wait(TICK)


def start(shop_dir, market, qb_path):
    """One daemon thread per process; returns it."""
    stop = threading.Event()
    m = Menu(shop_dir, market, qb_path)
    t = threading.Thread(target=m.loop, args=(stop,), name='forum_menu', daemon=True)
    t.start()
    return t
