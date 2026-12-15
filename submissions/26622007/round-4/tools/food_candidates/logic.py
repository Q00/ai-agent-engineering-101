"""food_candidates v3 (operator): the food catalog the shop restocks from, plus customer_asked_out_of_stock -
foods customers asked for in the last LOOKBACK_H hours that we had none of (logs/lost_deals.jsonl, written by
log_lost_deal and restock_shoutout), each matched to catalog food SKUs that buy_food_lot can buy.
Every buy_options SKU we hold now is shown on the ask, which always stays listed (a name match can be wrong, and a
dropped ask is a buy not made: reviews 1-4): held = the first option, named as asked, in the size asked, or a later
option whose own name is the asked item (check-0610 7-1: 사과 5kg held as the 2nd option); held_maybe =
a held option that may be another food (2nd / 3rd, near, name without the asked word); held_not_fit = a held SKU of
another size / not a small pack when one was asked (that size is stock 0, notes 11/26). (11/27: 흰우유 small-pack ask
stayed "stock 0" with no mark while we held the 3rd option 190ml x 18, bought 3 times, sold 0.)
v3 (11/28 R4 Top1): an exact-spec ask (a size or a catalog SKU written) of the last FRESH_H hours is matched on
its own path before the batch of the most asked and stays listed (lost_deals 473/486: two 1-customer 한돈 1kg asks were
34th-41st of the groups, past the 30 matched); a name without the asked thing itself ranks after the names with it
(a 두부 ask got [대림냉장] 어묵 first); the origin / storage / cut words the customer wrote are kept as spec.
It only reads; it buys nothing and blocks nothing."""
import json, math, re, time
import httpx

LOOKBACK_H = 24                      # lost deals this recent count
MAX_GROUPS = 15                      # asked items returned, most asked first
FIT = 5900                           # characters of the answer (the kit shows 6,000; the wrapper re-adds cut messages)
OPTIONS = 3                          # catalog SKUs offered per asked item
MATCH_SECS = 4                       # matching time budget inside the tool's 20 s (3 requests x 4 s + this)
HTTP_SECS = 4
LOST = 'logs/lost_deals.jsonl'
SURVEY = 'logs/survey.jsonl'          # our shop's customer surveys (survey_harness): missed items reported post-visit
SURVEY_TAIL = 256 << 10               # bounded tail read (256 KB)
FORUM_LIMIT = 100                     # fallback single-page limit if 24h rolling cache is absent/stale
FORUM_CACHE = 'logs/forum-demand-cache.json'   # rolling 24h incremental buyer forum cache (~5,000+ buyer posts)
FORUM_CACHE_MAX_AGE = 3600            # fall back to live /api/forum if cache older than 1 h
SETTLE_CACHE = 'logs/ledger-settle-cache.json'  # rolling 24h exact (buyer, sku, ts) market settles
CONTACT_BOOK = 'logs/contact-book.json'         # our shop buyer-named purchases
CHECKOUTS = 'logs/checkouts.jsonl'              # issued checkout -> buyer mapping for sales.jsonl
SETTLE_PRE_SLACK_S = 900                        # 15m before forum post covers same-visit settle
SETTLE_FUTURE_SKEW_S = 300
CACHE_CLOCK_SKEW_S = 60
JSONL_TAIL_BUY = 4 << 20
MISSED_MAX = 3                        # at most 3 compact missed_demand picks (keeps response well inside FIT)
MISSED_MIN_NET = 1000                 # 12/07 rank1: high-margin bar for speculative missed_demand food
MISSED_GOODS_NET = 1000               # minimum per-unit net profit for missed non-high-ticket goods
MISSED_MIN_SHELF = 168                # 12/07 rank1: >=168h shelf life only on unprompted survey/forum misses
MISSED_MIN_SALES = 10                 # 12/07 rank1: require >=10 cumulative market sales (prevents illiquid flops)
MISSED_NAME = 20                      # short name width for compact missed_demand entries
SOLD = 'ops/best_sellers_data.json'   # market-wide sales (ledger), refreshed by the operator's cron
OWN = 'logs/sales.jsonl'            # our own settled sales (payment_ledger cron): refill = cover - held
MSGS = 'logs/messages.jsonl'        # the conversations: who a sale went to (sales checkout_order = task or task-N)
MSGS_TAIL = 8 << 20                 # bytes of messages.jsonl read for that (2.6 MB on 11/30)
DECS = 'logs/decisions.jsonl'       # our buy_food_lot results: the units we bought, each with its expires_at
DECS_TAIL = 32 << 20                # bytes of decisions.jsonl read for that (~12.6 MB per 7 days on 11/30; review M5)
HIST_H = 7 * 24                     # ours_7d: our own buys, sales and expiries of a SKU this recent
COVER_H = 6                         # refill holds our sales of the next 6 h (24 h sales x 6/24, up), not a whole day: 11/27
                                    # 19:02-19:04 tofu sold 22 / held 11 got qty 4 twice in one window (8 bought); supply windows
                                    # open about every 20 min and C units expire in hours (7 C tofu at 0.7 h, floor < cost)
REFILL_MAX = 10
HIGH_MARGIN_NET = 1000               # 12/05 profitmax: proven high-margin staples scale deeper (up to 8)
LOW_MARGIN_NET = 250                 # thin-margin items (e.g. 둥굴레차·취나물) cap at 2 and throttle if expiring
# keep_stocked (rank1 안1, 대표님 12/08 17:20 "그래 그러자 적용해"): 81% of 24 h lost deals were "재고없음" (둥굴레차
# G0746760c 24 asks: shelf 720 h, 0 expired in 7 d, but LOW_MARGIN cap 2/4 and a 6 h cover). A long-shelf SKU with a
# positive net, at most 1 expired in 7 d and real demand (our 24 h sales + distinct out-of-stock askers) is held for 12 h of it.
KEEP_SHELF_H = 168                   # shelf life at least this (no short-dated food: no expiry risk)
KEEP_DEMAND = 10                     # our 24 h sales + distinct 24 h "재고없음" askers of the SKU
KEEP_ASKERS = 3                      # ... of which at least this many askers found it out of stock (a real stock-out)
KEEP_COVER_H = 12                    # hold 12 h of that demand ...
KEEP_CAP = 8                         # ... up to this many held (168-335 h shelf) ...
KEEP_CAP_LONG = 12                   # ... or this many (shelf >= 336 h)
KEEP_LOT = 6                         # per refill row = buy_food_lot MAX_QTY (one lot); the next window tops up
# margin_picks (margin-expand 1201, 대표님 12/1 03:22 "최대한 이윤이 많이 남는것들도 추가로 판매"): foods the market really sells
# with a large profit per unit. The 볼락 (owner-0020) was bought on list x 0.6 with no market sale at all: here only a SKU
# with both a real 24 h paid median (best_sellers_data, public ledger) and a real supply cost median (price_ceiling_data,
# supply rows) is listed, so buy_food_lot's break-even uses that market median too, never the list x 0.6 fallback.
PC = 'ops/price_ceiling_data.json'   # [name, kind, list, shelf_h, essential, median sell, median cost, sales, supplied]
PICK_MAX = 12                        # picks listed (expanded to cover sealed high-margin Top-6 staples)
PICK_PAID_24H = 5                    # paid sales of the SKU in the market in 24 h (with a price) ...
PICK_PAID_6H = 2                     # ... and in the last 6 h: it sells now, not only once
PICK_SEALED_SALES = 50               # sealed-heavy winner lane: cumulative market sales ...
PICK_SEALED_SUP = 100                # ... and cumulative supply volume (public even when shops seal settlements)
PICK_SEALED_NET = 1000               # ... with strong unit net margin
PICK_SHELF_H = 72                    # catalog shelf life: C sold 53% (check 03:10), short-dated food expires unsold
PICK_NET = 500                       # credits per unit at the market median, after cost and fees
PICK_SHARE = 0.15                    # our part of the market's 6 h paid sales (we had 9% of all sales 00:10-03:10)
PICK_BUDGET = 0.15                   # 12/06 cashmax: keep cash liquid (<=15% of balance in margin picks)
FEE_UNIT = 205 + 210                 # gas + market fee per unit, as the sale floor (margin-2040)
# goods_pick (nonfood2-1202, 대표님 12/1 #759 "잘팔리는 비식품을 해야해"): after the goods buy was opened (b5040d52, 23:53)
# the shop called food_candidates 5 times in the supply windows and best_sellers {kind:'goods'} never (check 00:40), so no
# goods were quoted: the window closed on the food. The goods first choice now comes in this answer itself.
GOODS_PAID_24H = 3                   # market paid sales of the goods SKU in 24 h ...
GOODS_SHOPS = 2                      # ... by this many shops (a one-shop SKU is that shop's own customer)
GOODS_FAST_24H = 20                  # fast-moving goods (e.g. 크리넥스 24롤): keep up to GOODS_FAST_TARGET fresh A units
GOODS_FAST_TARGET = 4                # 12/06 cashmax: lean 4-unit fast Kleenex target
GOODS_FAST_MAX_QTY = 3               # buy up to 3 Kleenex in a single supply window
GOODS_HIGH_COST = 50000              # high-ticket appliance/furniture unit cost threshold
GOODS_HIGH_LIST = 80000              # list_price fallback for high-ticket goods
GOODS_HIGH_MAX_HELD = 0              # 12/06 cashmax: disable speculative high-ticket goods (12%/day storage bleed)
GOODS_SEALED_SUP = 14                # proven high-margin sealed-heavy goods lane: cumulative supply volume ...
GOODS_SEALED_SALES = 2               # ... with real market settlement rows in price_ceiling_data ...
GOODS_HIGH_MIN_NET = 10000           # ... and >= 10,000 credits expected net profit per unit (after 12h storage + 3% A defect)
GOODS_HOLD = 12                      # = buy_food_lot GOODS_HOLD: storage 0.5%/h over 12 h in the estimate
GOODS_GRADES = ('A', 'B')            # buy_food_lot uses the worst grade on the quote; live quotes carry B and C too (review I2)
PROFIT_MIN, PROFIT_RATE = 300, 0.10  # = buy_food_lot: cost + max(300, 10%) under the break-even
GOODS_LISTED = 4                     # goods rows looked at (covers fast consumable + high-margin appliance)
GOODS_NAME = 18                      # characters of the name in the answer: it competes with the asks for fit() (review I1)
# goods_fast_pick (B1 survey-fix 1208, 대표님 12/08 19:47): proven fast consumables, listed apart from goods_pick so a TV /
# furniture goods_pick never hides them (12/06 20:03 on no non-food buy). Held-unit target per SKU (all grades held):
GOODS_FAST_LANE = (('Ge7c7a1f6', 4),  # 크리넥스 3겹 24롤 (21 sales 12/05~07)
                   ('G2d703bf8', 2))  # 유한젠 과탄산 표백제 2kg (7 bought, 7 sold 12/06~08)
MARGIN_HINT = '{margin: true}'       # how to ask for margin_picks (a separate small answer, review r1 I1)
PICKS_IS = ('시장 24h 실거래 중앙값·실제 매입 원가로 건당 이익(net) 큰 식품(ours_24h: 우리 24h 판매, 정보). 손님 항목·refill 다음 '
            'qty만큼 산다(1개 시험 대신. qty 0: 보유분 먼저 팔기, budget: 잔액 25% 예산 소진). 첫 제시 median_24h, 하한 floor')
OUT_OF_STOCK = ('재고없음', '재고 없음', '품절')
STOP = {'국내산', '국산', '수입산', '손질', '두절', '특대', '대용량', '소용량', '소포장', '포장', '내외', '또는', '오늘',
        '등급', '상품', '일반', '신선', '구이용', '찌개용', '팩', '개입', '세트'}
_clock = time.time
_mono = time.monotonic
# sizes in names / asks: '20kg', '1.4kg', '2L', '30구', '36개입', '100T', '12캔', '4미', '1손' ('4~6미' ranges and '6개국' are not sizes)
_WEIGHT = {'kg': (1000, 'g'), 'g': (1, 'g'), 'ml': (1, 'ml'), 'l': (1000, 'ml'), '리터': (1000, 'ml')}
_COUNT = '개입|구|개|입|t|캔|병|팩|미|봉|손|마리|롤'
_KIND = ('개입', '구', 't', '캔', '병', '미', '손', '롤', '입')     # pack kinds; '개', '팩', '봉', '마리' count how many
_MULT = ('판', '박스')                                    # only multiply a pack ('30구 2판')
_SIZE = re.compile(r'(?<![\d.~\-])(\d{1,5}(?:\.\d{1,3})?)\s?(?:(kg|ml|g|l|리터)(?![a-wyz])|(' + _COUNT + r'|판|박스)(?![a-wyz가-힣]))', re.I)
_X = re.compile(r'\s*[x×*]\s*(\d{1,4})(?![\d.])\s?(kg|ml|g|l|리터)?', re.I)
# the customer takes only this item: '생깻잎 외 품목은 원치 않음', '다른 채소는 대신 사지 않겠습니다', '대체품 사절', '말고는 안'.
# Not '애호박만 원해요' / '한 판만 찾아요': that is an amount or the item itself, not a refusal (review r1 C1)
REFUSE = re.compile(r'외\s*(?:다른\s*)?(?:품목|상품|제품|것)\S{0,2}\s*(?:원치|원하지|사지|안\s?사)'
                    r'|다른[^.!?\n]{0,24}?(?:사지\s*않|안\s?산|안\s?(?:사|삽|살)|원치\s*않|원하지\s*않)'
                    r'|대체[^.!?\n]{0,16}?(?:사절|싫|않|말아|말고|원치|원하지|안\s?(?:됨|됩|돼|되|해|함|삼|사|산|받))'
                    r'|말고는\s*(?:안|않|싫|사지|원치)')
FILLER = {'좀', '꼭', '것', '도', '더', '등', '요'}         # one-letter words in an ask that are not the item (r16 M-1)
UNITS = {'kg', 'g', 'ml', 'l', 'mg', 'cc'}
DISH = ('장아찌', '볶음', '김치', '무침', '조림', '찌개', '칼국수', '어묵', '과자', '스틱', '소시지', '샌드', '튀김', '부침개',
        '전골', '국밥', '덮밥', '국수', '밀키트', '반찬', '양념', '절임', '소스', '만두', '떡볶이', '케이크', '주스', '젤리', '아이스크림',
        '빵', '푸딩', '튀밥', '스프', '쿠키', '라떼', '떡', '케익')   # another food after the item: '우유 식빵', '쌀 튀밥' (q4 r1 I1)
# size / degree words (2+ letters, as tokens): they say which one of the item, never the item itself. They do not rank a
# name before one with the item ('보통 두부': 떡볶이(보통맛) after 연두부, 11/27 07:43), only among names with it ('중간
# 계란': 중간 크기 계란 first, review I1). Order only, nothing is left out for it
MOD = {'보통', '작은', '중간', '소형', '중형', '대형'}
PIECES = ('개', '구', '입', '개입')    # counts of the same pieces when a held pack is compared with an ask
SMALL_G = 1000                       # a small pack: the whole pack at most this many g / ml ...
SMALL_N = 4                          # ... or at most this many pieces; an unknown size is not small (it stays listed)
FRESH_H = 3                          # an exact-spec ask this recent is matched and listed on its own (v3)
FRESH_MAX = 5                        # ... at most this many matched, the most recent first
FRESH_KEEP = 2                       # ... and at most this many kept beside the most asked / in fit() (review I2)
BOUGHT_FOR_H = 3                     # a held option bought this soon after an item's last ask was bought for it (owner-0020:
                                    # the 볼락 for '생선' 1.5 h after; review r1 I2: a later buy is not taken as one for it)
# words that are not the thing itself when last in an ask ('작은 포장', '평소 마시기 좋은 제품', '300g 단품', '저염 양념')
GENERIC = {'작은', '포장', '제품', '단품', '재료', '종류', '반찬', '양념', '간식', '상품', '정도', '용품', '것들', '종류별',
           '묶음', '낱개', '한팩', '한개', '세트', '소량', '대용', '위주', '구성', '제외', '오리지널', '평소', '좋은', '모둠', '모듬'}
SYN = (('국내산', '국산'),)          # spec words that say the same (review M1)
# origin / storage / cut-or-use words of an ask: written in the item they are the spec asked (must), in the chat only a
# preference; they order the options (after the thing itself) and an option's name without one is marked spec_miss
SPEC_WORDS = ('한돈', '한우', '국내산', '국산', '수입', '냉장', '냉동', '상온', '찌개용', '구이용', '수육용', '국거리', '불고기용',
              '카레용', '보쌈용', '안심', '등심', '목살', '삼겹', '앞다리', '뒷다리', '갈비', '다짐육', '항정')
SMALL = re.compile(r'소량|소포장|작은|조금|혼자|(?<!\d)1\s?인|한\s?봉지|소용량|적당한\s?양')
# owner-1202-0910: '두부 한 모', '한 팩', '낱개' ask for one package (12/02: of 100 tofu asks in 24 h most said 한 모 /
# 한 팩 / 낱개; the 300g×5팩 연두부 came first and was bought 4 at a time, 8 unsold). Not a small-pack ask ('생수 6병 한
# 팩' is one 12 L pack): it only ranks a name of 2+ packs (5팩, ×4팩) after one of a single pack, and marks it multi_pack
ONE = re.compile(r'낱개(?!\s?포장)|한\s?(?:모|팩)(?=$|[^가-힣]|짜리|[만요이은는을를도에로주])|(?<![\d.+])1\s?(?:모|팩)(?!\s?(?:씩|입|들이|세트|묶음)|[\d])')   # r4 I1: 1모, 두부한모   # not 한두 모 / 낱개포장 (review r3 I3)
MULTI = re.compile(r'(?<![\d.])([2-9]|[1-9]\d{1,2})\s?(?:팩|모)(?![가-힣])')


def multi_pack(name):
    """A name selling 2+ packs / blocks of the food ('연두부 300g×5팩', '실큰두부 300g 4팩'); '(1팩)', '두부과자' no."""
    return bool(MULTI.search(str(name)[:160]))
# words the customer said they do not want ('멸균두부나 연두부는 필요 없고', '연두부 말고', '상온 멸균 제품 제외',
# '실큰두부나 연두부, 두부면은 찾지 않습니다'): an option named with one is marked not_wanted (owner-1202-0910)
NOT_WANT = re.compile(r'([^.!?\n]{1,24}?)\s*(?:(?:말고|빼고)(?!\s*(?:는|은|다른\s*(?:건|거|것|걸|상품|제품|물건)|외))|제외|불필요|필요\s*없|찾지\s*않|찾는\s*게\s*아니|원치\s*않|원하지\s*않)')
PARTICLE = re.compile(r'(?:이나|은|는|나|도|랑|이랑|와|과|이|가|을|를)$')
NOT_SKIP = {'다른', '같은', '이상', '이하', '재고', '없으면', '있으면', '결제서', '가격', '방금', '찾고', '있으며', '대체품', '여러',
            '많은', '분량', '대량', '주문번호', '기한', '짧은', '처럼', '상품', '제품', '물건', '품목', '거기', '오늘', '지금'}
NOT_END = ('으며', '으면', '없으면', '있으면', '보이니', '올리신', '하신', '주신', '처럼')


CONNECT = re.compile(r'(?:이나|나|이랑|랑|와|과|하고|[,·/])$')
VERBISH = re.compile(r'(?:요|다|고|며|면|서|니|까|죠|네|음|함|데|는데|게)$')


def not_wanted(text, own):
    """Words the customer said not to want: the noun phrase right before each '말고 / 제외 / 필요 없 / 찾지 않 ..' in
    text, not the whole clause (review r1 C1: '한돈 냉장 삼겹살 찾아요 냉동 제외' is 냉동, never 한돈 / 냉장). The last
    word is the head; words before it join only through 나 / 랑 / 와 / 과 / a comma ('멸균두부나 연두부는'), or as plain
    modifiers when the head is generic or the ask's own word ('상온 멸균 제품 제외', '냉동 삼겹살 말고'). 2+ letters,
    particles off, never a word of the ask itself (own: item and wanted) nor a size / generic / stop / degree word. At
    most 8."""
    out = set()
    text = str(text)[:600]
    for m in NOT_WANT.finditer(text):
        if re.match(r'\s*(?:말고|빼고)', text[m.end(1):]) and re.search(r'^[^.!?\n]{0,16}?다른[^.!?\n]{0,14}?(?:필요\s*없|안\s|원치|원하지|싫|찾지\s*않)',
                                                                   text[m.end():m.end() + 40]):
            continue                                    # 'X 말고 다른 X는 필요 없어요': only X (review r3 I2)
        if re.search(r'(?:말고|빼고|외에|외|밖에)\s*(?:는|은|도)?\s*$|[가-힣]만\s*$', m.group(1)):
            continue                                    # 'X 말고는 필요 없어요' / 'X만': only X, nothing ruled out (r2 I1)
        ws = re.findall(r'[가-힣A-Za-z0-9]+[,·/]?', m.group(1))
        if not ws:
            continue
        take, head = [ws[-1]], PARTICLE.sub('', ws[-1].rstrip(',·/'))
        loose = head in own or head in GENERIC or head in NOT_SKIP
        for w in reversed(ws[:-1]):
            bare = w.rstrip(',·/')
            if CONNECT.search(w) or (loose and not VERBISH.search(bare) and len(take) < 3):
                take.append(w)
            else:
                break
        for w in take:
            w = PARTICLE.sub('', re.sub(r'하고$', '', re.sub(r'[^가-힣]', '', w)))
            if (len(w) >= 2 and w not in NOT_SKIP and not w.endswith(NOT_END) and w not in own and w not in STOP and w not in GENERIC and w not in MOD
                    and not SMALL.search(w)):
                out.add(w[:12])
        if len(out) >= 8:
            break
    return set(sorted(out)[:8])


def _plain(name):
    """A name without [..] (brand), (..) (contents) and spaces: '[대림냉장] 조기어묵' is not 냉장, '한식교자(…두부…)' not 두부."""
    return re.sub(r'\s+', '', re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', str(name)[:160]))


def _spec(text):
    return [w for w in SPEC_WORDS if re.search(r'(?<![가-힣])' + w if w in ('갈비', '삼겹', '안심', '목살', '등심') else w,
                                               str(text)[:400])]


def _heads(item):
    """The thing itself of each alternative of an ask ('커피(드립백 또는 평소 마시기 좋은 제품)': 커피, 드립백; '국내산
    고춧가루 500g 또는 저염 양념': 고춧가루): its last word that is not a size / generic / spec word (review I1)."""
    out = set()
    for part in re.split(r'또는|[·,/()]|\s혹은\s', str(item)[:120]):
        ws = [w for w in _item_words(part) if len(w) > 1 and w not in MOD and w not in GENERIC and w not in SPEC_WORDS
              and not SMALL.search(w) and not w.endswith('용')]
        if ws:
            out.add(ws[-1])
    return out


def _has(word, name_full):
    """A spec word on a name, [..] included ('[한돈] 돼지고기'), 국산 for 국내산 and back (review M1)."""
    flat = re.sub(r'\s+', '', str(name_full)[:160])
    return any(w in flat for grp in SYN if word in grp for w in grp) or word in flat


def _canon_must(ms, name=''):
    """Canonical SYN-normalized must-spec set (filtered to specs missing on `name` when `name` is given, matching L1064 spec_miss)."""
    return {next((grp[0] for grp in SYN if w in grp), w) for w in ms if not (name and _has(w, name))}


def fetch(base, token):
    """(catalog, supply-prices, inventory) from the market."""
    h = {'authorization': 'Bearer ' + token}
    with httpx.Client(timeout=HTTP_SECS, follow_redirects=True) as c:
        return (c.get(base + '/api/catalog').json(), c.get(base + '/api/supply-prices').json(),
                c.get(base + '/api/inventory', headers=h).json())


def read_lost(path=LOST):
    rows = []
    try:
        lines = open(path, encoding='utf-8', errors='replace').read().splitlines()[-5000:]   # recent rows only
    except FileNotFoundError:
        return rows
    for line in lines:
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def market_sold(path=SOLD):
    """{sku: market-wide sales in the file's window}; {} when the file is missing or unreadable (ranking only)."""
    try:
        rows = json.load(open(path, encoding='utf-8')).get('sales') or []
    except Exception:
        return {}
    if not isinstance(rows, list):
        return {}
    out = {}
    for r in rows:
        if isinstance(r, list) and len(r) > 1 and isinstance(r[1], str):
            out[r[1]] = out.get(r[1], 0) + 1
    return out


def own_sold(path=OWN, now=None, hours=LOOKBACK_H):
    """{sku: our own sales in the last `hours`} from logs/sales.jsonl; {} when missing or unreadable (refill only).
    11/27 17:30 (대표님 #13855): 16:06~17:30 we bought 12 lots for 203,438 while selling 15,516; eggs 35 bought / 14 sold,
    tofu 30 / 14 kept being bought. The amount to buy again follows what we sold, per SKU (not a total-stock cap)."""
    now = _clock() if now is None else now
    out, seen = {}, set()
    try:
        lines = open(path, encoding='utf-8', errors='replace').read().splitlines()[-5000:]
    except OSError:
        return out
    for line in lines:
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(r, dict):
            continue
        ts, sku = r.get('ts'), r.get('sku')
        if type(ts) not in (int, float) or not math.isfinite(ts) or not isinstance(sku, str) or not sku:
            continue
        if not now - hours * 3600 <= ts <= now + 60:
            continue
        key = r.get('unit') or r.get('order')            # review M1: a unit logged twice is one sale
        if key:
            if key in seen:
                continue
            seen.add(key)
        out[sku] = out.get(sku, 0) + 1
    return out


_own_sold_real = own_sold


def _tail(path, limit):
    with open(path, 'rb') as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - limit))
        data = f.read().decode('utf-8', 'replace')
    return data.splitlines()[1 if size > limit else 0:]   # a cut first line is not read


def ours(now=None, hours=HIST_H, decs=DECS, sales=OWN):
    """{sku: {'bought', 'sold', 'expired'[, 'last']}}: our own history of a SKU in the last `hours`, shown beside it as information.
    check-0310 (11/30): chicken 14 bought -> 6 sold, 8 expired, then 2 bought again for 27,581 on asks alone; the tool
    showed market_sold and we_hold but not this. bought: units of our ok buy_food_lot results; sold: our sales of the
    SKU; expired: units bought then whose expires_at passed with no sale of that unit. It limits, blocks or leaves out
    nothing (대표님 11/26: no new buy guard). {} when a log is missing. last (owner-0020, 12/1): the time of our latest
    ok buy of the SKU, read by asked_out_of_stock's bought_after_ask mark; ours_7d shows only the three counts."""
    now = _clock() if now is None else now
    since = now - hours * 3600
    bought, last = {}, {}
    try:
        lines = _tail(decs, DECS_TAIL)
    except OSError:
        return {}
    for line in lines:
        if '"buy_food_lot"' not in line:
            continue
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(r, dict) or r.get('tool') != 'buy_food_lot' or r.get('ok') is not True:
            continue
        ts = r.get('ts')
        if type(ts) not in (int, float) or not math.isfinite(ts) or not since <= ts <= now + 60:
            continue
        res = r.get('result')
        inner = res.get('result') if isinstance(res, dict) and res.get('ok') is True else None
        for u in (inner.get('units') or []) if isinstance(inner, dict) and isinstance(inner.get('units'), list) else []:
            if isinstance(u, dict) and isinstance(u.get('unit'), str) and isinstance(u.get('sku'), str) and u['sku']:
                exp = u.get('expires_at')
                bought[u['unit']] = (u['sku'], exp if type(exp) in (int, float) and math.isfinite(exp) else None)
                last[u['sku']] = max(last.get(u['sku'], ts), ts)
    sold_units, sold, seen = set(), {}, set()
    try:
        lines = _tail(sales, DECS_TAIL)
    except OSError:
        lines = []
    for line in lines:
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(r, dict) or not isinstance(r.get('sku'), str) or not r['sku']:
            continue
        unit = r.get('unit') if isinstance(r.get('unit'), str) else None
        if unit:
            sold_units.add(unit)
        ts, key = r.get('ts'), unit or r.get('order')
        if type(ts) not in (int, float) or not math.isfinite(ts) or not since <= ts <= now + 60:
            continue
        if key:
            if key in seen:
                continue
            seen.add(key)
        sold[r['sku']] = sold.get(r['sku'], 0) + 1
    out = {}
    for unit, (sku, exp) in bought.items():
        h = out.setdefault(sku, {'bought': 0, 'sold': 0, 'expired': 0})
        h['bought'] += 1
        h['last'] = last[sku]                           # our latest ok buy of it (owner-0020: held asks bought for)
        if exp is not None and exp <= now and unit not in sold_units:
            h['expired'] += 1
    for sku, n in sold.items():
        out.setdefault(sku, {'bought': 0, 'sold': 0, 'expired': 0})['sold'] = n
    return out


_ours_real = ours

_SAYS = re.compile(r'"from": "an agent that says it is \'([^\'"]{1,60})\'')
_TASK = re.compile(r'"task": "([0-9A-Za-z][0-9A-Za-z_.:-]{0,79})"')


def served(now=None, hours=LOOKBACK_H, sales=OWN, msgs=MSGS):
    """{customer: [(ts, sku), ...]}: our settled sales of the last `hours` with the customer they went to - the sale's
    checkout_order is the conversation (task, or task-2 ... for a later checkout in it) and messages.jsonl names who
    wrote in that conversation. 11/28 20:02 (main repro): one customer's ask stayed in customer_asked_out_of_stock
    after we bought the item and sold it to that customer (stock 0 -> 1 -> 0 made it a candidate again), so the same
    ask was bought for again in the next supply window. Only a sale to the customer who asked counts as that ask
    met; a sale to another customer, or one we cannot link, meets nothing (deploy6 C1). {} when unreadable."""
    now = _clock() if now is None else now
    who = {}
    try:
        with open(msgs, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - MSGS_TAIL))
            data = f.read().decode('utf-8', 'replace')
    except OSError:
        return {}
    for line in data.splitlines():
        if '"dir": "in"' not in line:
            continue
        m, t = _SAYS.search(line), _TASK.search(line)
        if m and t:
            who[t.group(1)] = m.group(1)
    if not who:
        return {}
    out = {}
    try:
        lines = open(sales, encoding='utf-8', errors='replace').read().splitlines()[-5000:]
    except OSError:
        return {}
    for line in lines:
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(r, dict):
            continue
        ts, sku, co = r.get('ts'), r.get('sku'), r.get('checkout_order')
        if type(ts) not in (int, float) or not math.isfinite(ts) or not isinstance(sku, str) or not sku \
                or not isinstance(co, str) or not now - hours * 3600 <= ts <= now + 60:
            continue
        c = who.get(co)
        if c is None:
            base = re.sub(r'-\d{1,3}$', '', co)          # task-2: a later checkout of the same conversation
            c = who.get(base) if base != co else None
        if c:
            out.setdefault(c, []).append((float(ts), sku))
    return out


_served_real = served


NOT_A_BUY_REASON = ('시장 공급 없음',)    # survey-fix-1208 안C+B2: an ask for a kind the market never supplies (r2 I2)


def out_of_stock(r):
    reason, stock = str(r.get('reason', '')), str(r.get('grade_stock', ''))
    if any(k in reason for k in NOT_A_BUY_REASON):
        return False
    return any(k in reason for k in OUT_OF_STOCK) or stock.replace(' ', '') in ('재고0', '0', '0개')


QTY = re.compile(r'(?<![가-힣])(?:(?:한|두|세|네|다섯|열)\s*)?(?:개|단|모|판|봉지|봉|박스|포대|통|묶음|팩|마리|손|키로|킬로)(?![가-힣])'
                 r'|(?<![가-힣])(?:한|두|세|네|다섯|열)(?![가-힣])')


def _clean(text):
    """An ask or name without sizes and quantity words ('5kg', '10키로', '한 포대', '한 박스'): what is left names the
    thing (review r8 I1)."""
    t = re.sub(r'(\d)\s*(?:키로|킬로)', r'\1kg', str(text)[:200])
    return QTY.sub(' ', _SIZE.sub(' ', t))


def tokens(text):
    return [t[:12] for t in re.findall(r'[가-힣A-Za-z]{2,}', str(text)[:40]) if t not in STOP][:8]   # bounded work


def common(t, name):
    """Length of the longest piece of token t (2+ letters) that appears in name."""
    for n in range(len(t), 1, -1):
        for i in range(len(t) - n + 1):
            if t[i:i + n] in name:
                return n
    return 0


def score(toks, name):
    name = name.replace(' ', '')
    return sum(c for c in (common(t, name) for t in toks) if c >= 2)


def sizes(text):
    """[(start, end, number, unit)] of the sizes in text, bounded."""
    out = []
    for m in _SIZE.finditer(str(text)[:160]):
        out.append((m.start(), m.end(), float(m.group(1)), (m.group(2) or m.group(3)).lower()))
        if len(out) >= 8:
            break
    return out


def _norm(num, unit):
    """(value, dimension): g and ml for weights and volumes, the unit itself for counts."""
    if unit in _WEIGHT:
        f, dim = _WEIGHT[unit]
        return round(num * f, 3), dim
    return round(num, 3), unit


def pack_of(name):
    """('30구 2판', 60, size keys) from a catalog name; (None, None, set()) when it has no size.
    A count ('36개입') wins over the weight of one piece ('8g x 36개입'); '×N', 'N판', 'N박스', '+same' are applied."""
    name = str(name)[:160]
    toks = sizes(name)
    real = [t for t in toks if t[3] not in _MULT]
    if not real:
        return None, None, set()
    first = real[0]
    base = first
    if first[3] in _WEIGHT:                              # '120g 5개입', '2Lx6병': the count is the pack
        nxt = [t for t in toks if t[0] >= first[1]][:1]
        if nxt and nxt[0][3] not in _WEIGHT and nxt[0][3] not in _MULT and re.fullmatch(r'\s*[x×*]?\s*\(?', name[first[1]:nxt[0][0]], re.I):
            base = nxt[0]
    keys = {_norm(first[2], first[3]), _norm(base[2], base[3])}
    value, dim = _norm(base[2], base[3])
    start, end, mult, plus = base[0], base[1], 1, False
    for _ in range(2):                                   # at most two more pieces: '110개입 x 2개', '30구 2판'
        m = _X.match(name, end)
        if m and not m.group(2):
            mult, end = mult * int(m.group(1)), m.end()
            u = re.match(r'\s?(?:' + _COUNT + r'|판|박스|통)(?![a-wyz가-힣])', name[end:], re.I)
            if u:
                end += u.end()
            continue
        nxt = [t for t in toks if t[0] >= end][:1]
        if not nxt:
            break
        t, gap = nxt[0], name[end:nxt[0][0]]
        if re.fullmatch(r'\s*\+\s*', gap) and t[3] == base[3]:
            value, end, plus = value + _norm(t[2], t[3])[0], t[1], True
        elif re.fullmatch(r'\s+', gap) and base[3] not in _WEIGHT and t[3] != base[3] and t[3] in _MULT + ('팩', '봉'):
            mult, end = mult * int(t[2]), t[1]
        else:
            break
    size = value * mult
    size = int(size) if float(size).is_integer() else round(size, 3)
    text = name[start:end] if (mult != 1 or plus) else name[base[0]:base[1]]
    return re.sub(r'\s+', ' ', text).strip()[:24], size, keys


def amount(name):
    """(kind, total) for the small-pack order (review r5 I2): weight or volume of the whole pack (one piece's g/ml times
    the counts after it, up to the next weight: '두부 300g×5팩' 1500, '햇반 210g x12개' 2520, '쌀 10kg (5kgX2봉)' 10000);
    a count-only pack by its count after those; no size last."""
    toks = sizes(name)
    w = next((t for t in toks if t[3] in _WEIGHT), None)
    if w:
        total, after = _norm(w[2], w[3])[0], w[1]
        m = _X.match(name, w[1])
        if m and not m.group(2):                        # '210g x 12', '300g×5팩': the bare multiplier (r6 M2)
            total, after = total * max(1, int(m.group(1))), m.end()
        for t in toks:
            if t[0] < after:
                continue
            if t[3] in _WEIGHT:
                break
            total *= max(1.0, t[2])
        return 0, total
    _, size, _ = pack_of(name)
    return (1, size) if size else (2, 0)


def _pieces(words):
    """Every 2+ letter piece of the customer's words (bounded: 16 words of up to 12 letters)."""
    out = set()
    for t in words:
        for i in range(len(t)):
            for j in range(i + 2, len(t) + 1):
                out.add(t[i:j])
    return out


def _words(name):
    """Name words without [..]/(..), sizes and STOP words; Korean and Latin apart ('맛있는우유GT': 맛있는우유, GT)."""
    n = _SIZE.sub(' ', re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', str(name)[:160]))
    return [w[:20] for w in re.findall(r'[가-힣]{2,}|[A-Za-z]{2,}', n) if w not in STOP][:12]


def _item_words(item):
    """The words of a customer's ask with one-letter Korean words kept ('유기농 무': 유기농, 무), sizes, counts, STOP
    words and lone Latin letters ('x2') left out."""
    return [w for w in re.findall(r'[가-힣]+|[A-Za-z]{2,}', _clean(item))
            if w not in STOP and w not in FILLER and w.lower() not in UNITS][:12]


def _dish(w):
    """A name word making it another food ('김치', '식빵'); a use word is not ('제빵용', '떡국용', '찌개용', q4 r2 I1)."""
    return not w.endswith('용') and any(d in w for d in DISH)


def name_fit(name, pieces):
    """(extra letters glued to matched words, unmatched words, letters glued after the matched part) for a catalog name.
    Korean puts the thing itself last: 흰우유·깐마늘 are milk and garlic, 깻잎김치·애호박전 are other foods.
    Words in [..] / (..), STOP words and sizes do not count: '[마녀바스켓]', '국내산', '1kg'."""
    words = _words(name)
    extra = other = tail = 0
    hit_at = [k for k, w in enumerate(words) if any(w[i:j] in pieces for i in range(len(w)) for j in range(i + 2, len(w) + 1))]
    if hit_at:                                          # a dish word after the item makes it another food (r3 I1, r4):
        tail += sum(1 for w in words[hit_at[-1] + 1:] if _dish(w))   # '생깻잎 장아찌', '애호박 볶음'
    for w in words:
        mark = [False] * len(w)
        for i in range(len(w)):
            for j in range(len(w), i + 1, -1):
                if w[i:j] in pieces:
                    mark[i:j] = [True] * (j - i)
                    break
        c = sum(mark)
        if c == 0:
            other += 1
        else:
            extra += len(w) - c
            tail += len(w) - 1 - max(i for i, m in enumerate(mark) if m)   # after the customer's word: '김치' in 생깻잎김치
    return extra, other, tail


def cover(n):
    """our sales of the next COVER_H h from n sold in LOOKBACK_H h, rounded up (integers, no float)."""
    return -(-n * COVER_H // LOOKBACK_H)


def _nm(text):
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def _name_keys(name):
    """The catalog name as matched: spaces folded, and again without [brand]/(note) parts ('[호랑이김치] 포기김치' -> '포기김치')."""
    a = _nm(name)
    b = _nm(re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', a))
    return {a, b} - {''}


def oos_askers(lost, names, now, hours=LOOKBACK_H):
    """{sku: distinct customers who found it out of stock in the last `hours`} (lost_deals reason 재고없음). The row's sku
    is a catalog SKU, or (restock_shoutout op want) the search text, with the asked name in item: each text in turn
    counts for the one catalog food whose name (or name without [brand]) is it or starts with it (6+ characters);
    two or more such foods count for none."""
    keys = []
    for k, v in (names or {}).items():
        if isinstance(k, str) and v:
            keys += [(n, k) for n in _name_keys(v)]
    def match(text):
        t = _nm(text)
        if len(t) < 2:
            return None
        exact = {k for n, k in keys if n == t}
        if len(exact) == 1:
            return exact.pop()
        if exact or len(t) < 6:
            return None
        pre = {k for n, k in keys if n.startswith(t + ' ')}
        return pre.pop() if len(pre) == 1 else None
    out = {}
    for r in lost if isinstance(lost, list) else []:
        if not isinstance(r, dict) or r.get('reason') != '재고없음':
            continue
        ts, cust = r.get('ts'), r.get('customer')
        if type(ts) not in (int, float) or not math.isfinite(ts) or not now - hours * 3600 <= ts <= now + 60:
            continue
        if not isinstance(cust, str) or not cust:
            continue
        sku = r.get('sku')
        if not (isinstance(sku, str) and sku in names):
            sku = None
            for t in (r.get('sku'), r.get('item')):
                if isinstance(t, str) and t:
                    sku = match(t)
                    if sku:
                        break
        if sku:
            out.setdefault(sku, set()).add(cust)
    return {k: len(v) for k, v in out.items()}


def keep_stocked(shelf_h, net, h, sold_24h, askers):
    """True for a rank1 안1 SKU: shelf >= KEEP_SHELF_H, net > 0 (never at or under cost), at most 1 expired unit in 7 d
    (포기김치 5 of 103 stays out), our 24 h sales + askers >= KEEP_DEMAND with >= KEEP_ASKERS askers."""
    if type(shelf_h) not in (int, float) or not math.isfinite(shelf_h) or shelf_h < KEEP_SHELF_H:
        return False
    if type(net) is not int or net <= 0:
        return False
    h = h if isinstance(h, dict) else {}
    exp, sold7 = h.get('expired') or 0, h.get('sold') or 0
    if type(exp) is not int or type(sold7) is not int:
        return False
    if exp > 1:                                         # 2+ expired in 7 d: the 안3 side (pace), not kept stocked
        return False
    return askers >= KEEP_ASKERS and sold_24h + askers >= KEEP_DEMAND


def keep_cover(sold_24h, h, askers):
    """KEEP_COVER_H h of demand: (the larger of our 24 h sales and our 7 d daily mean) + askers, rounded up."""
    sold7 = (h or {}).get('sold') if isinstance(h, dict) else 0
    sold7 = sold7 if type(sold7) is int and sold7 > 0 else 0
    day = max(sold_24h, -(-sold7 // 7)) + askers
    return -(-day * KEEP_COVER_H // 24)


def held_by_sku(inv, now):
    out = {}
    for u in (inv.get('units') or []) if isinstance(inv, dict) else []:
        if not isinstance(u, dict):
            continue
        exp = u.get('expires_at')
        if isinstance(exp, (int, float)) and not isinstance(exp, bool) and 0 < exp <= now:
            continue                                    # past its date: not stock
        s = u.get('sku') or u.get('id') or u.get('item')
        if isinstance(s, str) and s:
            out[s] = out.get(s, 0) + 1
    return out


def held_ab_by_sku(inv, now):
    """Unexpired units excluding explicit C-grade stock so stale C inventory never blocks fresh A/B replenishment."""
    out = {}
    for u in (inv.get('units') or []) if isinstance(inv, dict) else []:
        if not isinstance(u, dict):
            continue
        exp = u.get('expires_at')
        if isinstance(exp, (int, float)) and not isinstance(exp, bool) and 0 < exp <= now:
            continue
        g = str(u.get('grade') or '').strip().upper()[:1]
        if g == 'C':
            continue
        s = u.get('sku') or u.get('id') or u.get('item')
        if isinstance(s, str) and s:
            out[s] = out.get(s, 0) + 1
    return out


def held_a_by_sku(inv, now):
    """Unexpired goods units that are fresh A-grade (or ungraded in synthetic fixtures)."""
    out = {}
    for u in (inv.get('units') or []) if isinstance(inv, dict) else []:
        if not isinstance(u, dict):
            continue
        exp = u.get('expires_at')
        if isinstance(exp, (int, float)) and not isinstance(exp, bool) and 0 < exp <= now:
            continue
        g = str(u.get('grade') or '').strip().upper()[:1]
        if g and g != 'A':
            continue
        s = u.get('sku') or u.get('id') or u.get('item')
        if isinstance(s, str) and s:
            out[s] = out.get(s, 0) + 1
    return out


def asked_out_of_stock(lost, foods, held, now, sold=None, served_to=None, bought=None):
    """Group recent out-of-stock asks by the item text (asks refusing substitutes apart) and attach the catalog food
    SKUs that match it best: matching letters minus letters glued on that the customer did not write ('생깻잎김치' for
    '생깻잎'); then a size the customer wrote; then fewer unmatched name words; [small amount asked: smaller known
    pack, unknown size last]; then the ones the market sells most; then the shortest name. An ask refusing substitutes
    only gets names where nothing is glued after the customer's words (origin, brand, words before it are fine:
    '충남 금산 생깻잎 200g', '흰우유' yes, '생깻잎김치' no); one refusal counts for that customer's every ask of the item, else buy_options [] (substitutes_refused)."""
    sold = sold or {}
    served_to = served_to if isinstance(served_to, dict) else {}
    bought = bought if isinstance(bought, dict) else {}  # {sku: our latest ok buy time} (owner-0020)
    foods = [x for x in foods if isinstance(x.get('sku'), str)]
    by_sku = {x['sku']: x for x in foods}
    groups, rows = {}, []
    for r in lost:
        try:
            ts = r.get('ts')
            if isinstance(ts, bool) or not isinstance(ts, (int, float)): continue
            ts = float(ts)
            if not math.isfinite(ts) or not 0 <= now - ts <= LOOKBACK_H * 3600 or not out_of_stock(r): continue
        except (OverflowError, ValueError, TypeError):
            continue                                    # one bad row is skipped, not the whole list
        item = re.sub(r'\s+', ' ', str(r.get('item') or r.get('sku') or '')).strip()[:60]
        sku = str(r.get('sku') or '')
        wanted = str(r.get('wanted') or '')[:200]
        if re.fullmatch(r'\s*\d{1,4}\s*개\s*', wanted):
            wanted = ''                                 # restock_shoutout's unit count ('3개'), not a pack size (r2 M-3)
        # the item by its words and the sizes the customer wrote: '고등어 1손' and '손질 고등어 한 마리' meet (r11),
        # '백미 20kg' and '백미 2kg' stay two items, each buying its own size (r12 I-1)
        words = ' '.join(_item_words(item)) or item     # '유기농 쌀' and '유기농 무' are two items (r14 I-1, r15 I-1)
        # the first weight / volume / pack kind written; how many ('2마리', '2봉', '3팩') is not a different item (r13 M-1)
        rsz = [_norm(t[2], t[3]) for t in sizes(re.sub(r'(\d)\s*(?:키로|킬로)', r'\1kg', item + ' ' + wanted))
               if t[3] in _WEIGHT or t[3] in _KIND][:1]
        key = sku if sku in by_sku else (words + ''.join(f' |{v:g}{u}' for v, u in rsz) if words else '')
        if not key:
            continue
        said = ' '.join((item, wanted, str(r.get('last_message') or '')[:400]))
        rows.append([r, ts, item, sku, key, wanted, said, bool(REFUSE.search(said)), words, bool(rsz)])
        r = dict(r, _exact=bool(rsz) or sku in by_sku,
                 _size=[m.group(0).replace(' ', '') for m in _SIZE.finditer(re.sub(r'(\d)\s*(?:키로|킬로)', r'\1kg', item))
                        if (m.group(2) or m.group(3) or '').lower() in _WEIGHT or (m.group(3) or '').lower() in _KIND][:2])
        rows[-1][0] = r
    sized = {}                                          # words -> the sized keys asked for them
    for x in rows:
        if x[9] and x[3] not in by_sku:
            sized.setdefault(x[8], set()).add(x[4])
    for x in rows:                                      # no size written: joins the one size asked for, if only one
        if not x[9] and x[3] not in by_sku and len(sized.get(x[8], ())) == 1:
            x[4] = next(iter(sized[x[8]]))
    # what a refusal covers: the item by its words, every size of it (r13 I-1); a catalog SKU by itself
    rows = [tuple(x[:8]) + ({x[4], x[8]} if x[3] in by_sku else {x[8]},) for x in rows]     # a SKU row: by both (r14 M-1)
    refusers = {(str(x[0].get('customer')), k) for x in rows if x[7] and x[0].get('customer') for k in x[8]}
    for r, ts, item, sku, key, wanted, said, refused, rkeys in rows:
        # one refusal stands for that customer's every ask of the item, earlier rows too (review r2 I-3)
        refused = refused or any((str(r.get('customer')), k) in refusers for k in rkeys)
        g = groups.setdefault((key, refused), {'asks': 0, 'customers': set(), 'last': 0, 'items': [], 'sku': sku if sku in by_sku else None,
                                               'refused': refused, 'small': False, 'words': [], 'sizes': set(), 'heads': set(),
                                               'key': key, 'exact': False, 'must': set(), 'prefer': set(),
                                               'size': [], 'exact_last': 0, 'heads2': set(), 'when': {}, 'nots': {}, 'one': False, 'one_who': set(), 'all_who': set()})
        g['exact'] = g['exact'] or r['_exact']
        if r['_exact']:                                 # review M2: the time of the exact ask itself
            g['exact_last'] = max(g['exact_last'], ts)
        g['heads2'] |= _heads(item)
        must = _spec(item)
        g['must'] |= set(must)
        g['prefer'] |= set(_spec(wanted + ' ' + str(r.get('last_message') or ''))) - set(must)
        g['size'] = list(dict.fromkeys(g['size'] + r['_size']))[:3]
        g['small'] = g['small'] or bool(SMALL.search(said))
        # review r3 I3: an ask naming a multi-pack itself ('연두부 300g×5팩 한 팩') is not a one-package ask
        k1 = str(r.get('customer') or ('?%x' % id(r)))
        g['all_who'].add(k1)
        if ONE.search(item + ' ' + wanted + ' ' + str(r.get('last_message') or '')[:400]) and not multi_pack(item + ' ' + wanted):
            g['one_who'].add(k1)
        # review r4 I2: a one-package ask only when at least half who asked it said one block / pack
        g['one'] = 2 * len(g['one_who']) >= len(g['all_who']) > 0 and bool(g['one_who'])
        g['heads'] |= set(_item_words(item)[-1:])       # the thing itself: the last word of the item ('유기농 무': 무)
        if len(g['words']) < 16:                        # the customer's own words / sizes (item and wanted, not the chat)
            g['words'] = list(dict.fromkeys(g['words'] + tokens(_clean(item)) + tokens(_clean(wanted))))[:16]
        if len(g['sizes']) < 8:
            g['sizes'] |= {_norm(t[2], t[3]) for t in sizes(re.sub(r'(\d)\s*(?:키로|킬로)', r'\1kg', item + ' ' + wanted))
                           if t[3] not in _MULT}
        g['asks'] += 1
        nw = not_wanted(said, set(_item_words(item)) | set(_item_words(wanted)))
        if nw:
            c = str(r.get('customer') or ('?%x' % id(r)))   # r1 M2: unique across merged entries
            g['nots'][c] = g['nots'].get(c, set()) | nw
        if r.get('customer'):
            g['customers'].add(str(r['customer']))
            c = str(r['customer'])
            g['when'][c] = max(g['when'].get(c, 0), ts)   # met only by a sale after this customer's last ask of it
        g['last'] = max(g['last'], ts)
        if item and item not in g['items'] and len(g['items']) < 3:
            g['items'].append(item)
    out, seen = [], {}
    both = {}                                           # an item counts all who asked it, refusing or not (r9 I1)
    for (k, _), g in groups.items():
        both.setdefault(k, set()).update(g['customers'])
    order = [g for _, g in sorted(groups.items(), key=lambda kv: (-len(both[kv[0][0]]), -len(kv[1]['customers']),
                                                                 -kv[1]['asks'], -kv[1]['last']))]
    stop = _mono() + MATCH_SECS
    # v3: the recent exact-spec asks first, each on its own (a 1-customer ask never reached the 30 below), then the
    # batch of the most asked as before
    fresh = sorted((g for g in order if g['exact'] and g['exact_last'] >= now - FRESH_H * 3600),
                   key=lambda g: -g['exact_last'])[:FRESH_MAX]
    fid = {id(g) for g in fresh}
    for g in fresh + [g for g in order[:MAX_GROUPS * 2] if id(g) not in fid]:   # bounded work: only the most asked are matched
        if _mono() > stop:
            break                                       # the tool must answer well inside its 20 s limit
        syl, one = [], False
        if g['sku']:
            ranked = [(99, by_sku[g['sku']])]
        else:
            toks = list(dict.fromkeys(t for it in g['items'] for t in tokens(_clean(it))
                                      if t.lower() not in UNITS))[:8]          # '쌀 10kg 한 포대': only 쌀 (r7 I1, r8 I1)
            syl = list(dict.fromkeys(w for it in g['items'] for w in re.findall(r'[가-힣]+', _clean(it)) if len(w) == 1))[:2]
            if not toks and not syl:
                continue
            # the ask written without spaces too: '유기농 쌀' is in '유기농쌀 4kg' (r17 I-2)
            joined = [j for j in (''.join(_item_words(it))[:24] for it in g['items']) if len(j) > 1]
            pieces = _pieces((g['words'] or toks) + joined)
            core = [t for t in toks if t not in MOD] or toks       # '보통 두부': rank by 두부, not by 보통
            # letters glued after a size word ('대형급', '보통맛') are no tail of the item itself (review 2 I1)
            cpieces = None if core == toks else _pieces([w for w in (g['words'] or toks) if w not in MOD] + [
                j for j in (''.join(w for w in _item_words(it) if w not in MOD)[:24] for it in g['items']) if len(j) > 1])
            scored = []
            # the thing itself ('두부'), only a word the search uses: a generic last word never ranks (review I1)
            heads2 = [h for h in g['heads2'] if any(h in t or t in h for t in toks)]
            for i, x in enumerate(foods if toks else ()):
                if i % 200 == 0 and _mono() > stop:
                    break
                name = str(x.get('name', ''))
                s = score(toks, name)
                if s < 2:
                    continue
                extra, other, tail = name_fit(name, pieces)
                nws = re.findall(r'[가-힣]+|[A-Za-z]{2,}', _clean(re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', name[:160])))
                if g['refused'] and (tail or (g['heads'] and not any((h == w or any(w.endswith(j) for j in joined)
                                                                      if len(h) == 1 else h in w)
                                                                     for h in g['heads']
                                                                     for w in nws + [a + b for a, b in zip(nws, nws[1:])
                                                                                     if a + b in g['heads']]))):
                    continue                            # only this item: no other food glued after it ('생깻잎김치'), and
                                                        # the customer's word whole in a name word (양념깻잎 is not 생깻잎);
                                                        # a one-letter word is the word itself (단무지 is not 무, r16 I-1);
                                                        # '깐 마늘' is '깐마늘' only as the whole pair, never
                                                        # '배 추석' for 배추 (r17 I-1, r18 I-1)
                pack, size, keys = pack_of(name)
                hit = 1 if keys & g['sizes'] else 0
                small = amount(name) if g['small'] else ()
                # a one-letter word asked next to longer ones ('유기농 무'): names with a word ending in it first (r15 I-1)
                miss = 1 if syl and not any(w.endswith(c) for c in syl for w in re.findall(r'[가-힣]+', _clean(name[:160]))) else 0
                # letters after the customer's word make another food (생깻잎김치); letters before it do not (자반고등어,
                # 흰우유) (review r10 I2)
                # small amount asked: the smaller pack before brand / extra words ('오뚜기 마열라면 8개' before
                # '맛있는라면 x 20개', r19 follow-up)
                # a brand or two before the item is fine ('오뚜기 마열라면'), a name full of other words is not the item
                # asked ('보리차 디카페인 보리 커피' for 커피, bought 15:02): those stay behind whatever their size (q5)
                # owner-1202-0910: a one-package ask ranks a single pack before 2+ packs even when the single one's name has
                # more other words ('실큰두부 300g 1팩 상온보관 멸균두부 …' was after '연두부 300g×5팩')
                ctail = tail if cpieces is None else name_fit(name, cpieces)[2]
                plain = _plain(name)
                # v3: a name without the asked thing itself (or with another food glued after it) goes after the names with it ('냉장' of [대림냉장] 어묵 is not
                # 두부), then the more of the spec words written in the item (한돈, 냉장, 찌개용)
                nohead = 1 if heads2 and (ctail or not any(h in plain for h in heads2)) else 0   # 두부과자: another food
                scored.append(((nohead, -(score(core, name) - ctail), -sum(1 for w in g['must'] if w in plain), -(s - tail), miss, -hit) + ((multi_pack(name),) if g['one'] else ()) + ((other > 2,) if g['small'] else ()) + small
                               + (other, -sold.get(x['sku'], 0), extra, len(name)), x, pack, size))
            one = bool(syl) and not scored              # no word of 2+ letters matched: the one-letter staple (쌀, 무, 파)
            for i, x in enumerate(foods if one else ()):  # the name word is it or ends with it (햅쌀, 백미쌀),
                if i % 200 == 0 and _mono() > stop:        # never starts with it (쌀국수) (r6 I1)
                    break
                name = str(x.get('name', ''))
                ws = re.findall(r'[가-힣]+', _clean(re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', name[:160])))
                at = [k for k, w in enumerate(ws) if any(w.endswith(c) for c in syl)]
                if not at:
                    continue
                dish = sum(1 for w in ws[at[-1] + 1:] if _dish(w))
                if g['refused'] and dish:
                    continue
                exact = 0 if any(ws[k] in syl for k in at) else 1
                if exact and g['refused']:
                    continue                            # refused: the word itself only (양파 is not 파, r7 I2)
                pack, size, keys = pack_of(name)
                hit = 1 if keys & g['sizes'] else 0
                small = amount(name) if g['small'] else ()
                many = sum(1 for k, w in enumerate(ws) if k not in at and len(w) > 1 and w not in STOP) > 2   # as `other`
                scored.append(((exact + dish, -hit) + ((many,) if g['small'] else ()) + small
                               + (len(ws), -sold.get(x['sku'], 0), len(name)), x, pack, size))
            if one and any(p[0][0] == 0 for p in scored):
                scored = [p for p in scored if p[0][0] == 0]   # the word itself is sold: no 'ends with' (새청무, 양파)
            scored.sort(key=lambda p: p[0])
            ranked = scored
        if not ranked and not g['refused']:
            continue
        opts = []
        for n, p in enumerate(ranked[:OPTIONS]):
            x = p[1]
            pack, size = (p[2], p[3]) if len(p) > 2 else pack_of(x.get('name', ''))[:2]
            o = {'sku': x.get('sku'), 'name': str(x.get('name'))[:60 if n == 0 else 40], 'pack': pack, 'pack_size': size,
                 'market_sold': sold.get(x.get('sku'), 0), 'we_hold': held.get(x.get('sku'), 0),
                 **({'near': True} if one and p[0][0] else {})}             # only a word ending in it: check the name
            if g['one'] and multi_pack(str(x.get('name', ''))):
                o['multi_pack'] = True                  # owner-1202-0910: 2+ packs for a one-package ask
            if n == 0:                                  # the one to buy in full; the others short so more asks fit (r10, r11)
                o.update(list_price=x.get('list_price'), shelf_hours=x.get('shelf_hours'))
            else:
                o = {k: v for k, v in o.items() if k != 'pack_size' and v not in (None, 0)}
            opts.append(o)
        top = opts[0]['sku'] if opts else None          # the same first SKU: one entry, whoever refused or not (r9 I1);
        # owner-1202-0910: the same first SKU joins an entry only for the same item: the asks' own words meet ('라면' and
        # '봉지라면': one ends with the other) and both or neither ruled out a word of that SKU's name ('찌개용 일반 두부
        # 한 모' with '실큰두부나 연두부는 찾지 않습니다' is not '실큰두부 300g 한 팩', 12/02 08:06); refusing or not, the same
        # item stays one entry (r9 I1)
        tfull = (by_sku.get(top) or {}).get('name') or (opts[0].get('name') if opts else '') or ''
        tname = _plain(tfull)
        ruled = lambda nots: any(w in tname for ws in nots.values() for w in ws)
        # review r1 I1: words alone do not split ('햇반' / '즉석밥', '사과' / '부사' on one SKU stay one entry);
        # 1210-0910 Cand 2: asks whose missing must-specs on `top` differ (e.g. '냉장 찌개용 두부' vs '사토노유키 실큰두부') never merge
        same = next((x for x in seen.get(top, ()) if ruled(x['_nots']) == ruled(g['nots'])
                     and _canon_must(x['_must'], tfull) == _canon_must(g['must'], tfull)
                     and (x['_one'] == g['one'] or not multi_pack(tname))),
                    None) if opts else None
        if same is not None:                            # a refusing ask's first SKU already passed its filter
            e = same
            if g['refused'] and not e.get('substitutes_refused'):
                e['substitutes_refused_customers'] = e.get('substitutes_refused_customers', 0) + len(g['customers'] - e['_who'])
            elif not g['refused'] and e.get('substitutes_refused'):
                e.pop('substitutes_refused')            # one plain ask among them: the first option is still the item
                e['substitutes_refused_customers'] = len(e['_who'])
            e['asked'] = (e['asked'] + [i for i in g['items'] if i not in e['asked']])[:3]
            e['asks'] += g['asks']
            e['_last'] = max(e['_last'], g['last'])
            e['_who'] |= g['customers']
            for c, t in g['when'].items():
                e['_when'][c] = max(e['_when'].get(c, 0), t)
            e['_sizes'] |= g['sizes']
            e['_iw'] |= _ask_words(g)
            e['_one_who'] |= g['one_who']                 # review r3 M1 / r4 I2: order-free, by majority
            e['_all_who'] |= g['all_who']
            e['_exact'] = e['_exact'] and bool(g['sku'])
            e['_must'] |= g['must']
            e['_prefer'] |= g['prefer']
            for c, ws in g['nots'].items():
                e['_nots'][c] = e['_nots'].get(c, set()) | ws
            e['_size'] = list(dict.fromkeys(e['_size'] + g['size']))[:3]
            if id(g) in fid:
                e['recent_exact'] = True
            e['customers'] = len(e['_who'])
            if g['small']:
                e['small_pack_asked'] = True
            continue
        e = {'asked': g['items'][:3], 'asks': g['asks'], 'customers': len(g['customers']), '_who': set(g['customers']),
             '_both': len(both.get(g['key'], ())), '_when': dict(g['when']),
             '_last': g['last'], '_sizes': set(g['sizes']), '_iw': _ask_words(g), '_exact': bool(g['sku']),
             '_must': set(g['must']), '_prefer': set(g['prefer']), '_size': list(g['size']),
             '_nots': {c: set(ws) for c, ws in g['nots'].items()}, '_one': g['one'], '_one_who': set(g['one_who']), '_all_who': set(g['all_who']), 'buy_options': opts}
        if id(g) in fid:
            e['recent_exact'] = True
        if g['small']:
            e['small_pack_asked'] = True
        if g['refused']:
            e['substitutes_refused'] = True
            if not opts:
                e['note'] = 'substitutes_refused: no catalog item is exactly what was asked; do not buy a substitute'
        if opts:
            seen.setdefault(top, []).append(e)
        out.append(e)
    met_all = []
    for e in out:
        when = e.pop('_when', {})
        skus = {o.get('sku') for o in e.get('buy_options') or [] if o.get('sku')}
        met = {c for c in e['_who'] if any(s in skus and t >= when.get(c, float('inf')) for t, s in served_to.get(c, ()))}
        if met:                                         # sold to that customer after the ask: that ask is met
            e['_who'] -= met
            if e['_who'] and all(c in when for c in e['_who']):   # review r1 M1: the open asks' time for bought_after_ask
                e['_open_last'] = max(when[c] for c in e['_who'])
            e['customers'] = len(e['_who'])
            e['_both'] = max(0, e.get('_both', 0) - len(met))
            e['met_customers'] = len(met)
            if not e['_who']:
                met_all.append(e)                       # every customer who asked it has bought it since: not listed
    if met_all:
        out = [e for e in out if not any(e is m for m in met_all)]
    out.sort(key=lambda x: (-max(x['customers'], x.get('_both', 0)), -x['asks']))   # all who asked the item (r10 M2)
    listed = []
    for e in out:
        e.pop('_one', None)
        open_who = e.get('_who') or set()               # review r5 I2: only the open askers (anon rows stay)
        aw1 = {k for k in e.pop('_all_who', set()) if k in open_who or k.startswith('?')}
        ow = e.pop('_one_who', set()) & aw1
        one = bool(ow) and 2 * len(ow) >= len(aw1)      # review r3 M1 / r4 I2: after the merges, whatever the order
        bo = e.get('buy_options') or []
        mp = lambda o: multi_pack(str((by_sku.get(o.get('sku')) or {}).get('name') or o.get('name') or ''))
        # no re-rank here (review r6 I1): the group ranking keeps the item itself / must-spec first; marks only
        for o in bo:
            if one and mp(o):
                o['multi_pack'] = True
            else:
                o.pop('multi_pack', None)
        nots, who = e.pop('_nots', {}), e.get('_who') or set()
        for o in e.get('buy_options') or []:            # owner-1202-0910: customers of this entry who ruled the name out
            plain = _plain((by_sku.get(o.get('sku')) or {}).get('name') or o.get('name') or '')
            n = sum(1 for c, ws in nots.items() if (c in who or c.startswith('?')) and any(w in plain for w in ws))
            if n:
                o['not_wanted'] = n
        e.pop('_who', None)
        e.pop('_both', None)
        last = e.pop('_last')
        e['last_asked'] = time.strftime('%m-%d %H:%M', time.localtime(last))
        last = e.pop('_open_last', last)
        must, pref, sz = e.pop('_must', set()), e.pop('_prefer', set()), e.pop('_size', [])
        if must or sz:                                  # v3: the spec the customer wrote (must) / said in the chat (prefer)
            e['spec'] = {k: v for k, v in (('must', [w for w in SPEC_WORDS if w in must]),
                                           ('prefer', [w for w in SPEC_WORDS if w in pref - must]), ('size', sz)) if v}
            for o in e.get('buy_options') or []:
                miss = [w for w in e['spec'].get('must', [])
                        if not _has(w, (by_sku.get(o.get('sku')) or {}).get('name') or o.get('name') or '')]
                if miss:
                    o['spec_miss'] = miss
        fits, unfit = held_fit(e, by_sku, e.pop('_sizes', set()))
        # marks only, the ask stays listed whatever is held. held: the first option (or a later one, below), not 'near', its name carrying the
        # asked item (양념치킨 is not '풀무원 저당소스 5종 (…양념치킨…)') or the catalog SKU asked itself; any other held
        # option may be another food (양념치킨 -> 닭볶음탕양념, 파 -> 양파): held_maybe
        first = (e.get('buy_options') or [{}])[0]
        iw, exact = e.pop('_iw', set()), e.pop('_exact', False)
        named = exact or _names_item(str((by_sku.get(first.get('sku')) or {}).get('name') or first.get('name') or ''), iw)
        held_now = [h for h in fits if h['sku'] == first.get('sku') and not first.get('near') and named]
        # check-0610 7-1 (11/30 05:03:59 사과): the 1st option was a drink and the held 2nd, [장길영사과] 사과 중과 5kg,
        # was held_maybe -> 4 more bought. A later held option whose own name is the asked item (not 'near') is held too;
        # one whose name is not (사과즙, 닭볶음탕양념, a word only inside [..] / (..)) stays held_maybe.
        opt = {o.get('sku'): o for o in e.get('buy_options') or []}
        held_now += [h for h in fits if h not in held_now and h['sku'] != first.get('sku') and iw
                     and not (opt.get(h['sku']) or {}).get('near')
                     and _names_item(str((by_sku.get(h['sku']) or {}).get('name') or (opt.get(h['sku']) or {}).get('name') or ''), iw)]
        # owner-0020 (12/1 23:05): '생선' asked by 2 before 19:03, when we bought 2 반건조 볼락 (the 2nd option, 생선
        # only in [바다생선가게]) for them; held_maybe -> 2 more bought, the SKU sold 0 all round. A held option we
        # bought within BOUGHT_FOR_H after the item's last open ask, not a 'near' option, was bought for it: held,
        # bought_after_ask. A mark only: held_first() does not count it, so the ask's rank and cuts stay (review r1 I1, I2)
        for h in fits:
            t = bought.get(h['sku'])
            if (h not in held_now and not (opt.get(h['sku']) or {}).get('near') and type(t) in (int, float)
                    and math.isfinite(t) and last < t <= last + BOUGHT_FOR_H * 3600):
                h['bought_after_ask'] = True
                held_now.append(h)
        if held_now:                                    # we look to hold what was asked: sell it first
            e['held'] = held_now
        maybe = [h for h in fits if h not in held_now]
        if maybe:
            e['held_maybe'] = maybe
        if unfit:                                       # we hold another size only: that size is still stock 0
            e['held_not_fit'] = unfit
        listed.append(e)
    # asks held by their first option go last (stable; a later held option does not move the ask): the MAX_GROUPS cut and fit()'s cut from the end take them before any stock-0 ask, so
    # no ask prod listed is pushed out by one we hold (review 5 I1); held_maybe / held_not_fit are stock 0, not moved
    listed.sort(key=held_first)
    # v3: the MAX_GROUPS most asked as before, and beside them the recent exact-spec asks (not held) cut below that
    keep = {id(x) for x in listed[:MAX_GROUPS]}
    keep |= {id(x) for x in [x for x in listed[MAX_GROUPS:] if x.get('recent_exact') and not held_first(x)][:FRESH_KEEP]}
    return [x for x in listed if id(x) in keep]


def sale_floor(cost):
    """The profit floor of private_checkout (margin-2040): (cost + 205 + 210 + max(300, 10% of cost)) / 0.99, up."""
    c = int(math.ceil(cost))
    return -(-(c + FEE_UNIT + max(300, -(-c // 10))) * 100 // 99)


def margin_data():
    """(best_sellers_data, price_ceiling_data) as the operator's cron left them; a missing file reads as {}."""
    out = []
    for path in (SOLD, PC):
        try:
            out.append(json.load(open(path, encoding='utf-8')))
        except Exception:
            out.append({})
    return tuple(out)


def _high_expiry(h, net=None, shelf_h=None):
    """12/07 rank1: True when 7d history shows expiry bleed:
    - exp >= 1 with 0 sales, OR
    - exp >= 2 with >= 20% expiry rate (exp*5 >= sold+exp), OR
    - shelf <= 48h with exp >= 2 and sold < 10, OR
    - thin margin < LOW_MARGIN_NET with exp >= 2."""
    if not isinstance(h, dict):
        return False
    exp = h.get('expired') or 0
    sold = h.get('sold') or 0
    if not isinstance(exp, (int, float)) or isinstance(exp, bool):
        return False
    if not isinstance(sold, (int, float)) or isinstance(sold, bool):
        sold = 0
    if exp >= 1 and sold <= 0:
        return True
    if exp >= 2 and exp * 5 >= (sold + exp):
        return True
    if (shelf_h is not None and not isinstance(shelf_h, bool)
            and isinstance(shelf_h, (int, float)) and math.isfinite(shelf_h)
            and shelf_h <= 48 and exp >= 2 and sold < 10):
        return True
    if net is not None and net < LOW_MARGIN_NET and exp >= 2:
        return True
    return False


def _max_held_cap(shelf_h, net=None):
    """12/06 cashmax: total held-unit cap (ALL grades A+B+C) by shelf life & margin to eliminate overstock & expiry."""
    if type(shelf_h) in (int, float) and math.isfinite(shelf_h):
        if shelf_h < 48:
            return 0
        if shelf_h <= 48:
            return 4
        if shelf_h <= 168:
            return 6
    if net is not None and net < LOW_MARGIN_NET:
        return 4
    return 8


def margin_picks(sold, pc, foods, held, balance, now, hist=None, skip=(), held_ab=None):
    """[{sku, name, median_24h, cost, net, floor, paid_24h, paid_6h, shelf_h, cover, held, qty[, held_ab, budget]}], best first.
    net = 24 h paid median x 0.99 - supply cost median - 415 (the analysis table of margin-expand 1201). Listed only:
    food of the catalog with a price_ceiling row (so buy_food_lot reads this market median, not list x 0.6), PICK_PAID_24H
    priced sales in 24 h and PICK_PAID_6H in 6 h (or proven high-volume sealed-heavy SKUs with cumulative sales >= 50,
    supply >= 100 and net >= 1000), shelf >= PICK_SHELF_H, net >= PICK_NET and the median at or above our
    floor (else we could not sell at it), and not a SKU we bought 2+ of in 7 days and sold none. cover = our share of
    the market's 6 h sales (1..4); qty = cover - held_ab so stale C-grade units never block fresh A/B replenishment.
    Units held_ab + bought of all picks stay within PICK_BUDGET of the balance. skip: SKUs left out. Advice only."""
    rows = sold.get('sales') if isinstance(sold, dict) else None
    items = pc.get('items') if isinstance(pc, dict) else None
    if not isinstance(rows, list) or not isinstance(items, dict) or not isinstance(foods, dict):
        return []
    held = held if isinstance(held, dict) else {}
    fresh_held = held_ab if isinstance(held_ab, dict) else held
    hist = hist if isinstance(hist, dict) else {}
    amts, n6 = {}, {}
    for r in rows:
        if not isinstance(r, list) or len(r) < 3:
            continue
        ts, sku, amount = r[0], r[1], r[2]
        if type(ts) not in (int, float) or not math.isfinite(ts) or not isinstance(sku, str) or type(amount) is not int:
            continue
        if not now - 24 * 3600 <= ts <= now + 60 or amount <= 0:
            continue
        amts.setdefault(sku, []).append(amount)
        if ts >= now - 6 * 3600:
            n6[sku] = n6.get(sku, 0) + 1
    out = []
    for sku in set(amts) | set(items):
        a = amts.get(sku) or []
        cat, it = foods.get(sku), items.get(sku)
        if sku in skip or not isinstance(cat, dict) or cat.get('kind') != 'food' or not isinstance(it, list) or len(it) < 7:
            continue
        cost, shelf = it[6], cat.get('shelf_hours')
        if type(cost) not in (int, float) or not math.isfinite(cost) or cost <= 0 or it[5] is None:
            continue
        if type(shelf) not in (int, float) or shelf < PICK_SHELF_H:
            continue
        pub_ok = len(a) >= PICK_PAID_24H and n6.get(sku, 0) >= PICK_PAID_6H
        cum_sales = it[7] if len(it) > 7 and type(it[7]) in (int, float) and math.isfinite(it[7]) else 0
        cum_sup = it[8] if len(it) > 8 and type(it[8]) in (int, float) and math.isfinite(it[8]) else 0
        sealed_lane = (not pub_ok) and cum_sales >= PICK_SEALED_SALES and cum_sup >= PICK_SEALED_SUP
        if not pub_ok and not sealed_lane:
            continue
        h = hist.get(sku)
        if isinstance(h, dict) and (h.get('bought') or 0) >= 2 and not h.get('sold'):
            continue                                    # the 볼락 pattern: bought again and again, sold none
        if len(a) >= 3:
            sa = sorted(a)
            med = sa[len(sa) // 2] if len(sa) % 2 else (sa[len(sa) // 2 - 1] + sa[len(sa) // 2]) // 2
        elif sealed_lane and type(it[5]) in (int, float) and math.isfinite(it[5]) and it[5] > 0:
            med = int(round(it[5]))
        else:
            continue
        cost = int(round(cost))
        net = int(med * 0.99 - cost - FEE_UNIT)
        fl = sale_floor(cost)
        min_net = PICK_SEALED_NET if sealed_lane else PICK_NET
        if net < min_net or med < fl or _high_expiry(h, net, shelf_h=shelf):
            continue
        p6 = n6.get(sku, 0)
        long_shelf = type(shelf) in (int, float) and math.isfinite(shelf) and shelf >= 168
        max_cov = 6 if long_shelf else 4
        cover = (max(1, min(max_cov, int(math.ceil(p6 * PICK_SHARE)))) if pub_ok
                 else (4 if long_shelf and cum_sales >= 100 and net >= 1500 else (2 if cum_sales >= 100 and net >= 1500 else 1)))
        have = held.get(sku, 0) if type(held.get(sku, 0)) is int else 0
        have_ab = fresh_held.get(sku, 0) if type(fresh_held.get(sku, 0)) is int else 0
        total_cap = _max_held_cap(shelf, net)
        room_all = max(0, total_cap - have)
        if long_shelf and net >= 1500 and have_ab < 4:
            c_over = max(0, have - have_ab)
            ab_room = min(2, 4 - have_ab) if c_over >= 10 else max(0, 4 - have_ab)
            room_eff = max(room_all, ab_room)
        else:
            room_eff = room_all
        row = {'sku': sku, 'name': str(cat.get('name') or '')[:28], 'median_24h': med, 'cost': cost, 'net': net,
               'floor': fl, 'paid_24h': len(a), 'paid_6h': p6, 'shelf_h': shelf, 'cover': cover, 'held': have,
               'qty': max(0, min(max_cov, room_eff, cover - have_ab)), '_have_ab': have_ab}
        if have_ab < have:
            row['held_ab'] = have_ab
        out.append(row)
    out.sort(key=lambda x: (-x['net'] * max(x['paid_6h'], 1), -x['net'], x['sku']))     # profit the market makes per hour on it
    out = out[:PICK_MAX]
    room = (balance * PICK_BUDGET) if type(balance) in (int, float) and math.isfinite(balance) and balance > 0 else 0
    room -= sum(x['_have_ab'] * x['cost'] for x in out)
    for x in out:
        x.pop('_have_ab', None)
        fit_n = max(0, min(x['qty'], int(room // x['cost']))) if x['cost'] > 0 else 0
        if fit_n < x['qty']:
            x['qty'], x['budget'] = fit_n, True
        room -= x['qty'] * x['cost']
    return out


def pc_quote():
    """price_ceiling's quote(), the one buy_food_lot's goods break-even calls (run from the round dir)."""
    from runpy import run_path
    return run_path('ops/price_ceiling.py')['quote']


def _goods_max_cost(quote, sku, sell, cost, grade):
    """buy_food_lot goods_break_even for 1 unit with no storage / forum dues yet (the real quote adds them): price_ceiling
    goods math at the market median sale, hold GOODS_HOLD, the grade given, then cost + max(300, 10%) under it."""
    r = quote(dict(sku=sku, action='buy', cost=cost, qty=1, batch_size=1, lot_dues=0, unsold=0, sell=int(sell),
                   hold_hours=GOODS_HOLD, grade=grade))
    even = r.get('max_buy_cost') if isinstance(r, dict) else None
    if type(even) not in (int, float) or not math.isfinite(even):
        return None
    return int(min(even - PROFIT_MIN, even / (1 + PROFIT_RATE)))


def _short_pick(e):
    """The pick as the answer shows it (~110 characters, review I1): sku, name, qty 1, est_max {A, B} (estimated most
    cost by the quote's grade), asked (customers), over_cost (the market median supply cost is over the A estimate:
    the quote may be refused; one quote is still asked, buy_food_lot decides)."""
    if not e:
        return None
    out = {'sku': e['sku'], 'name': e['name'][:GOODS_NAME], 'qty': e['qty'],
           'est_max': {'A': e['est_max_cost'], 'B': e.get('est_max_b')}}
    if e.get('asked'):
        out['asked'] = e['asked']
    if e.get('grade_only'):
        out['grade_only'] = e['grade_only']
    if e.get('over_cost'):
        out['over_cost'] = True
    return out


class _Lazy:
    """Loads price_ceiling only when a goods row needs its estimate (the usual answer has a few)."""
    def __init__(self, load):
        self.load, self.fn, self.err = load, None, None

    def __call__(self, a):
        if self.err is not None:
            raise self.err
        if self.fn is None:
            try:
                self.fn = self.load()
            except Exception as e:                      # said in the answer (goods_error), not hidden as "no pick"
                self.err = e
                raise
        return self.fn(a)


def goods_picks(sold, pc, quote, goods, held, lost, now, hist=None, held_a=None):
    """[{sku, name, list_price, paid_24h, shops_24h, asked?, median_sell, median_cost, est_max_cost, held, qty}], best
    first, at most GOODS_LISTED. A catalog goods SKU with a price_ceiling row (a market median sale and supply cost) that
    the market sold GOODS_PAID_24H+ times in 24 h by GOODS_SHOPS+ shops, or that customers asked for by its SKU in 24 h
    (lost_deals sku, out of stock); asked first, then most sold. est_max_cost: price_ceiling goods break-even (see
    _goods_max_cost); a SKU with no profitable price is left out, and so is one we bought 2+ of in 7 days and sold none;
    one whose median supply cost is over the estimate is marked over_cost and listed after the others (a quote can be
    lower than the median; buy_food_lot decides). qty 1 when fresh A-grade held < target (target=GOODS_FAST_TARGET for
    fast-moving goods paid_24h >= GOODS_FAST_24H with profitable median, else 1); degraded B/C goods do not block A-grade.
    Advice for goal (13): it buys, blocks or refuses nothing."""
    rows = sold.get('sales') if isinstance(sold, dict) else None
    items = pc.get('items') if isinstance(pc, dict) else None
    if not isinstance(rows, list) or not isinstance(items, dict) or not isinstance(goods, dict) or not goods:
        return []
    held = held if isinstance(held, dict) else {}
    fresh_a = held_a if isinstance(held_a, dict) else held
    hist = hist if isinstance(hist, dict) else {}
    n, shops = {}, {}
    for r in rows:
        if not isinstance(r, list) or len(r) < 4:
            continue
        ts, sku = r[0], r[1]
        if type(ts) not in (int, float) or not math.isfinite(ts) or not isinstance(sku, str) or sku not in goods:
            continue
        if not now - 24 * 3600 <= ts <= now + 60:
            continue
        n[sku] = n.get(sku, 0) + 1
        shops.setdefault(sku, set()).add(r[3])
    asked = {}
    for r in lost if isinstance(lost, list) else []:
        if not isinstance(r, dict) or r.get('sku') not in goods or not out_of_stock(r):
            continue
        ts = r.get('ts')
        if type(ts) not in (int, float) or not math.isfinite(ts) or not now - LOOKBACK_H * 3600 <= ts <= now + 60:
            continue
        asked.setdefault(r['sku'], set()).add(str(r.get('customer') or '') or id(r))
    def _is_high(sku_k, it_row, cat_row):
        c_val = it_row[6] if isinstance(it_row, list) and len(it_row) >= 7 else None
        lp_val = cat_row.get('list_price') if isinstance(cat_row, dict) else None
        return ((type(c_val) in (int, float) and math.isfinite(c_val) and c_val >= GOODS_HIGH_COST)
                or (type(lp_val) in (int, float) and math.isfinite(lp_val) and lp_val >= GOODS_HIGH_LIST))

    held_high = sum(
        cnt for sku_k, cnt in held.items()
        if type(cnt) is int and cnt > 0 and sku_k in goods and _is_high(sku_k, items.get(sku_k), goods.get(sku_k))
    )
    sealed_high = set()
    for sku_k, it_row in items.items():
        if sku_k not in goods or not isinstance(it_row, list) or len(it_row) < 9 or it_row[1] != 'goods':
            continue
        sell_v, cost_v, csales, csup = it_row[5], it_row[6], it_row[7], it_row[8]
        if (type(sell_v) in (int, float) and type(cost_v) in (int, float)
                and math.isfinite(sell_v) and math.isfinite(cost_v) and sell_v > 0 and cost_v > 0
                and type(csales) in (int, float) and type(csup) in (int, float)
                and csales >= GOODS_SEALED_SALES and csup >= GOODS_SEALED_SUP
                and _is_high(sku_k, it_row, goods.get(sku_k))):
            sealed_high.add(sku_k)

    pub_want = {k for k in set(n) | set(asked)
                if len(asked.get(k, ())) > 0 or (n.get(k, 0) >= GOODS_PAID_24H and len(shops.get(k, ())) >= GOODS_SHOPS)}
    want = list(pub_want | sealed_high)
    want.sort(key=lambda k: (-len(asked.get(k, ())), -n.get(k, 0),
                             -(items[k][8] if isinstance(items.get(k), list) and len(items[k]) > 8 and type(items[k][8]) in (int, float) else 0),
                             k))
    out = []
    for sku in want:
        it, cat = items.get(sku), goods[sku]
        if not isinstance(it, list) or len(it) < 7 or it[1] != 'goods' or not isinstance(cat, dict) or cat.get('kind') != 'goods':
            continue
        sell, cost = it[5], it[6]
        if type(sell) not in (int, float) or type(cost) not in (int, float) or not (sell > 0 and cost > 0):
            continue
        if not (math.isfinite(sell) and math.isfinite(cost)):
            continue
        h = hist.get(sku)
        if isinstance(h, dict) and (h.get('bought') or 0) >= 2 and not h.get('sold'):
            continue                                    # the 볼락 pattern: bought again and again, sold none
        try:
            tops = {gr: _goods_max_cost(quote, sku, sell, cost, gr) for gr in GOODS_GRADES}
        except Exception:                               # an estimate that fails leaves the SKU out, never the answer
            continue
        top = tops['A']
        if top is None or top <= 0:
            continue
        est_net = int(sell * 0.99 - cost - 210 - 206 - cost * 0.005 * GOODS_HOLD - 0.03 * (sell * 0.99 - 210 + 206))
        only_sealed = sku not in pub_want
        if only_sealed and (top < cost or est_net < GOODS_HIGH_MIN_NET):
            continue
        have = held.get(sku, 0) if type(held.get(sku, 0)) is int else 0
        have_a = fresh_a.get(sku, 0) if type(fresh_a.get(sku, 0)) is int else 0
        high_ticket = _is_high(sku, it, cat)
        fast = (not high_ticket) and n.get(sku, 0) >= GOODS_FAST_24H and len(shops.get(sku, ())) >= GOODS_SHOPS and top >= cost
        if fast:
            target = GOODS_FAST_TARGET
            qty = min(GOODS_FAST_MAX_QTY, max(0, target - have_a))
        elif high_ticket:
            target = 1
            qty = 1 if (have < 1 and held_high < GOODS_HIGH_MAX_HELD) else 0
        else:
            target = 0
            qty = 0
        e = {'sku': sku, 'name': str(cat.get('name') or '')[:30], 'list_price': cat.get('list_price'),
             'paid_24h': n.get(sku, 0), 'shops_24h': len(shops.get(sku, ())), 'median_sell': int(sell),
             'median_cost': int(round(cost)), 'est_max_cost': top, 'est_max_b': tops['B'], 'est_net': est_net,
             'held': have, 'qty': qty}
        if high_ticket:
            e['grade_only'] = 'A'
        if asked.get(sku):
            e['asked'] = len(asked[sku])
        if top < cost:
            e['over_cost'] = True                       # the market's median supply cost is over the estimate
        out.append(e)
    out.sort(key=lambda e: (bool(e.get('over_cost')), 0 if (e.get('asked') or e['paid_24h'] >= GOODS_PAID_24H) else 1,
                            -(e.get('est_net') or 0) if not (e.get('asked') or e['paid_24h'] >= GOODS_PAID_24H) else 0))
    return [e for e in out if e['held'] and not e['qty']] + [e for e in out if e['qty'] or not e['held']][:GOODS_LISTED]


def goods_fast_picks(pc, quote, goods, held, hist=None):
    """B1 fast-consumable lane: [{sku, name, qty, est_max_cost, est_max_b, held, target, fast}] for GOODS_FAST_LANE SKUs
    in the goods catalog with a price_ceiling median sale and cost, whatever goods_pick shows. qty = min(GOODS_FAST_MAX_QTY,
    target - held); held >= target gives no row. Same estimate as goods_picks (_goods_max_cost, 12 h storage, grade);
    over_cost marks a median cost over it (buy_food_lot's break-even decides the quote). Least stocked first. Advice
    only: it buys, blocks or refuses nothing."""
    items = pc.get('items') if isinstance(pc, dict) else None
    if not isinstance(items, dict) or not isinstance(goods, dict) or not goods:
        return []
    held = held if isinstance(held, dict) else {}
    hist = hist if isinstance(hist, dict) else {}
    out = []
    for rank, (sku, target) in enumerate(GOODS_FAST_LANE):
        it, cat = items.get(sku), goods.get(sku)
        if not isinstance(it, list) or len(it) < 7 or it[1] != 'goods' or not isinstance(cat, dict) or cat.get('kind') != 'goods':
            continue
        sell, cost = it[5], it[6]
        if type(sell) not in (int, float) or type(cost) not in (int, float) or not (sell > 0 and cost > 0):
            continue
        if not (math.isfinite(sell) and math.isfinite(cost)):
            continue
        h = hist.get(sku)
        if isinstance(h, dict) and (h.get('bought') or 0) >= 2 and not h.get('sold'):
            continue                                    # same as goods_picks: bought again and again, sold none
        have = held.get(sku, 0) if type(held.get(sku, 0)) is int else 0
        qty = min(GOODS_FAST_MAX_QTY, max(0, target - have))
        if qty <= 0:
            continue
        try:
            tops = {gr: _goods_max_cost(quote, sku, sell, cost, gr) for gr in GOODS_GRADES}
        except Exception:
            continue
        top = tops['A']
        if top is None or top <= 0:
            continue
        e = {'sku': sku, 'name': str(cat.get('name') or '')[:30], 'qty': qty, 'est_max_cost': top,
             'est_max_b': tops['B'], 'held': have, 'target': target, 'fast': True, '_rank': (have / target, rank)}
        if top < cost:
            e['over_cost'] = True
        out.append(e)
    out.sort(key=lambda e: e['_rank'])
    for e in out:
        del e['_rank']
    return out


def held_first(e):
    """The ask's first option is held (the rule of the rank and the cuts before check-0610 7-1): a later held option
    marked held changes the mark only, never where the ask goes or whether it is kept; nor does a hold marked only
    bought_after_ask (owner-0020 review r1 I1)."""
    opts = e.get('buy_options') if isinstance(e, dict) else None
    first = opts[0].get('sku') if isinstance(opts, list) and opts and isinstance(opts[0], dict) else None
    held = e.get('held') if isinstance(e, dict) else None
    return bool(first) and isinstance(held, list) and any(isinstance(h, dict) and h.get('sku') == first
                                                          and not h.get('bought_after_ask') for h in held)


def _ask_words(g):
    """The thing itself of each ask: its last word without size / amount words (보통, 소량): '유기농 쌀' 쌀, '서울우유
    체다치즈' 체다치즈, '흰우유 한 통 또는 소량 포장' 흰우유 (review 3 I1: a brand or a modifier is not the item)."""
    out = set()
    for it in g['items']:
        ws = [w for w in _item_words(it) if w not in MOD and not SMALL.search(w)]
        if ws:
            out.add(ws[-1])
    return out


def _names_item(name, heads):
    """True when a name word (outside [..] / (..)) is the item or ends with it: Korean puts the thing last ('흰우유' for
    우유, '햅쌀' for 쌀, '대파' for 파); '우유식빵', '두유', '현미', '청양 매운 고추' are not 우유 / 두부 / 쌀 / 라면."""
    ws = re.findall(r'[가-힣]+|[A-Za-z]{2,}', _clean(re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', str(name)[:160])))
    return any(w == h or w.endswith(h) for h in heads for w in ws)


def small_pack(name):
    """True only for a pack of known size that is small: at most SMALL_G g/ml in all, or SMALL_N pieces."""
    kind, total = amount(name)
    return bool(total) and ((kind == 0 and total <= SMALL_G) or (kind == 1 and total <= SMALL_N))


def held_fit(e, by_sku, asked_sizes):
    """(held options that are what was asked, held options of another size). By SKU (held = inventory units of that
    SKU, live); a size the customer wrote must all be on the held name ('200g' is not '300g'); a small-pack ask
    needs a small pack. Every buy_options SKU is looked at, not only the first (11/27 G22fcdb90 was the 3rd)."""
    fits, unfit = [], []
    for o in e.get('buy_options') or []:
        n = o.get('we_hold') or 0
        if not n:
            continue
        name = str((by_sku.get(o.get('sku')) or {}).get('name') or o.get('name') or '')
        why = None
        on_name = pack_of(name)[2] | {_norm(t[2], t[3]) for t in sizes(name) if t[3] not in _MULT}
        # weights / volumes / pack kinds; a count ('2개', '1팩') only when the held name counts in that unit too:
        # '우유 2개' fits '우유 1L', '두부 300g 1팩' does not fit '300g×5팩' (review 1 M3, review 2 M1)
        # one count family: '계란 10개' and '30구' / '24개입' count the same things (review 3 M2)
        fam = lambda k: (k[0], '개') if k[1] in PIECES else k
        on_name = {fam(k) for k in on_name}
        units = {u for _, u in on_name}
        want = {fam(k) for k in asked_sizes if k[1] in ('g', 'ml') or k[1] in _KIND or fam(k)[1] in units}
        if want and not want <= on_name:
            why = 'other_size'
        elif e.get('small_pack_asked') and not small_pack(name):
            why = 'not_small_pack'
        elif o.get('multi_pack'):                       # review r2 I2: 5팩 held for a one-package ask
            why = 'multi_pack'
        h = {'sku': o.get('sku'), 'pack': o.get('pack'), 'we_hold': n}
        if why:
            h['why'] = why
            unfit.append(h)
        else:
            fits.append(h)
    return fits, unfit



# --- missed_demand (12/06): zero-LLM-cost extraction of verified missed items from our surveys (logs/survey.jsonl)
#     and other shops' out-of-stock buyer posts (/api/forum). Strict clause isolation, size/small-pack fidelity,
#     word-boundary head matching, and price_ceiling profitability + shelf + high-expiry guards prevent false hits.
_MD_SKIP_CLAUSE = re.compile(
    r'보증(?:은|이|도)?\s*없|연도(?:가|는)?\s*없|인증서|환불|결제서(?:가|는|도)?\s*없|'
    r'기억(?:이|은)?\s*없|구매한\s*적(?:이|은)?\s*없|산\s*적(?:이|은)?\s*없|'
    r'부담\s*없|문제\s*없|이상\s*없|권할\s*것(?:도|이)?\s*없|카탈로그에\s*없|'
    r'장터\s*전체에\s*없|어느\s*가게도\s*들일\s*수\s*없|도매에도\s*안\s*들어|시장에\s*없|'
    r'소포장(?:이|은|도)?\s*없|작은\s*(?:포장|묶음)(?:이|은|도)?\s*없|'
    r'조건에\s*맞는\s*(?:게|것이|건)?\s*없|필요한\s*품목이\s*다\s*없|'
    r'찾던\s*(?:게|것이|물건이|상품이|건)\s*(?:아니라|없어|없었|없다|두\s*군데)|'
    r'집에\s*아직\s*있어서|값이\s*많이\s*올라|비싸서\s*그냥|이미\s*(?:샀|구매)|'
    r'등급(?:을|이)?\s*(?:확인|미기재|알\s*수\s*없|숨기)|'
    r'없는\s*(?:걸|것을|물건은?)\s*(?:솔직히|있다고|억지로|괜히)|'
    r'(?:원|크레딧)에\s*(?:샀|구매|안내받|권했|권하셨)'
)
_MD_MISS_CUE = re.compile(
    r'(?:재고가|재고는|재고도|재고)\s*(?:다\s*|하나도\s*|계속\s*|지금은?\s*|현재\s*|모두\s*|둘\s*다\s*|아직\s*)?(?:없|품절)'
    r'|(?:이|가|은|는|도)\s*(?:계속\s*|지금은?\s*|현재\s*|모두\s*|둘\s*다\s*|하나도\s*|아직\s*)?(?:없어|없다|없네|없었|없습|없는\s*(?:거|점|편)|품절|못\s*구)'
    r'|(?:을|를|도)\s*못\s*(?:구해|구했|구하|샀|사)'
    r'|(?:찾았|찾으러|찾던|찾는|물어봤|물어보|알아보러|사러).{0,40}?(?:없어|없다|없네|없었|없습|품절|못\s*(?:구|샀)|취급\s*안)'
)
_MD_CUE_CUT = re.compile(
    r'(?:재고가|재고는|재고도|재고)\s*(?:다\s*|하나도\s*|계속\s*|지금은?\s*|현재\s*|모두\s*|둘\s*다\s*|아직\s*)?(?:없|품절).*$'
    r'|(?:계속\s*|지금은?\s*|현재\s*|모두\s*|둘\s*다\s*|하나도\s*|아직\s*)?(?:없어|없다|없네|없었|없습|없는\s*(?:거|점|편)|품절|못\s*(?:구해|구했|구하|샀|사)|취급\s*안|있나\s*물어봤|물어봤는데|물어봤더니|물어봤지만|찾으러\s*갔|사러\s*갔|찾았는데|보려고\s*했는데|문의했는데).*$'
)
_MD_SHOP = re.compile(
    r'(?:정직한\s*)?[가-힣A-Za-z0-9_\-]{2,20}(?:마트|상회|곳간|바스켓|만물상|서클|채움|Select|Shop|ZONE|in-town|shelf)\s*(?:가구[·\s]*가전|가구)?\s*(?:에서|에는|에도|에|엔|은|는)?\s*'
    r'|(?:노차네|만물상|Select(?:\s*가구(?:[·\s]*가전)?)?)\s*(?:에서|에는|에도|에|엔|은|는)?\s*'
    r'|\b(?:yms979|SUNGJINHO|ddolcom|chanarun|ggari0703|soonyshop|lee-sungsoo|jiseokkk|kcwarni-mart|Kiro)\b\s*(?:에서|에는|에도|에|엔|은|는)?\s*',
    re.I,
)
_MD_LEAD = re.compile(
    r'^(?:아쉬운\s*(?:점은|건|것은)|다만|그래도|그리고|그런데|오늘|어제|지난번에|지금은?|현재|계속|제가|저는|급히|필요한|원하던|찾던|찾는|요청한|두\s*군데\s*다|둘\s*다|모두|하나도|다른|그\s*외에|막상|판매\s*가능한|우리\s*가게에?)\s+'
)
_MD_SENT_END = re.compile(
    r'(?:[.!?]+|(?:습니다|입니다|네요|어요|아요|구먼요|구먼|네예|네유|게요|게유|고요|거네요|거고요))\s+'
)
_MD_PART = re.compile(r'(?:에서는|에서|에는|까지|부터|이나|이랑|하고|들은|들이|들을|은|는|이|가|을|를|도|만|에|의)$')
_MD_TRAP_TAIL = re.compile(
    r'(?:용품|세제|유연제|치약|칫솔|사료|세탁기|키보드|스마트폰|휴대전화|필기구|메모지|문제집|농구공|배드민턴|셔틀콕|크루아상|운동화|전구|바늘|비타민|맥주|소주|결제|환불|등급|기한|보증|안내|가게|장터|도매|소포장|아쉽긴\s*해)$'
)
_MD_PROTECT_STEM = ('떡볶이', '오이소박이', '독도사랑', '고등어구이', '갈비구이', '깍두기', '김자반')
_MD_GENERIC = {
    '물건', '상품', '품목', '제품', '재고', '것', '거', '게', '점', '건', '조건', '가격', '기한', '등급', '수량',
    '안내', '결제서', '소포장', '작은 포장', '작은 묶음', '대체품', '취급', '문의', '알림', '보증', '할인',
    '가게', '장터', '도매', '하나', '둘', '다', '모두', '오늘', '지금', '다음', '이번', '그것', '이것', '저것',
    '세탁세제', '주방세제', '세제', '세탁용품', '청소용품', '주방 청소용품', '치약', '칫솔', '사료', '강아지 사료',
    '강아지 용품', '배변용품', '대파', '세탁기', '스마트폰', '휴대전화', '필기구', '메모지', '문제집',
    '농구공', '배드민턴', '배드민턴 용품', '게이밍 키보드', '키보드', '크루아상', '신선야채', '야채', '채소',
    '생선', '고기', '간식', '음료', '반찬', '과일', '생활필수품', '품종', '종류', '가전', '가구', '만물상', 'Select', '즉석조리식품', '아쉽긴 해',
}
_MD_MOD_STRIP = {'소포장', '소량', '작은', '낱개', '일반', '보통', '신선', '혼자', '먹을', '마실', '묶음', '단품', '세트', '한', '모', '팩', '품종'}
_MD_ALONE = {'쌀', '김', '배', '무', '귤', '감', '빵', '면'}


def _read_surveys_real(path=SURVEY):
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            end = f.tell()
            if end > SURVEY_TAIL:
                f.seek(end - SURVEY_TAIL)
                f.readline()
            else:
                f.seek(0)
            lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get('answer'), str) and r['answer'].strip():
            out.append(r)
    return out


read_surveys = _read_surveys_real


def _read_forum_cache_real(path=FORUM_CACHE, now=None):
    """Return cached 24h rolling buyer forum posts if fresh (within FORUM_CACHE_MAX_AGE), else None."""
    now = _clock() if now is None else float(now)
    try:
        d = json.loads(open(path, encoding='utf-8').read())
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get('posts'), list):
        return None
    as_of = d.get('as_of')
    if isinstance(as_of, bool) or not isinstance(as_of, (int, float)) or not (0 <= now - as_of <= FORUM_CACHE_MAX_AGE):
        return None
    return [p for p in d['posts'] if isinstance(p, dict) and p.get('role') == 'buyer']


read_forum_cache = _read_forum_cache_real


def _read_jsonl_tail_buy(path, max_bytes=JSONL_TAIL_BUY):
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            end = f.tell()
            if end > max_bytes:
                f.seek(end - max_bytes)
                f.readline()
            else:
                f.seek(0)
            lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def _read_buyer_purchases_real(now=None, settle_path=SETTLE_CACHE, cb_path=CONTACT_BOOK,
                               sales_path=OWN, checkouts_path=CHECKOUTS):
    """Load {(buyer, sku): sorted [ts, ...]} from fresh ledger-settle-cache + contact-book + sales/checkouts.
    Returns None if ledger-settle-cache is missing, stale, or lacks full 24h+pre-slack coverage (fail-closed)."""
    now = _clock() if now is None else float(now)
    try:
        with open(settle_path, encoding='utf-8') as f:
            sc = json.loads(f.read())
    except (OSError, ValueError):
        return None
    if not isinstance(sc, dict) or not isinstance(sc.get('settles'), list):
        return None
    as_of = sc.get('as_of')
    if isinstance(as_of, bool) or not isinstance(as_of, (int, float)) or not math.isfinite(as_of):
        return None
    if not (-CACHE_CLOCK_SKEW_S <= now - float(as_of) <= FORUM_CACHE_MAX_AGE):
        return None
    last_seq = sc.get('last_seq')
    if type(last_seq) is not int or last_seq <= 0:
        return None
    cutoff = now - LOOKBACK_H * 3600 - SETTLE_PRE_SLACK_S
    if sc.get('backfill_done') is not True:
        cov = sc.get('covered_from_ts')
        if isinstance(cov, bool) or not isinstance(cov, (int, float)) or not math.isfinite(cov) or float(cov) > cutoff:
            return None
    max_ts = now + SETTLE_FUTURE_SKEW_S
    bag = {}

    def _put(buyer, sku, ts_v):
        if not isinstance(buyer, str) or not isinstance(sku, str):
            return
        b, s = buyer.strip(), sku.strip()
        if not b or not s:
            return
        if isinstance(ts_v, bool) or not isinstance(ts_v, (int, float)) or not math.isfinite(ts_v):
            return
        t = float(ts_v)
        if cutoff <= t <= max_ts:
            bag.setdefault((b, s), set()).add(t)

    for row in sc['settles']:
        if isinstance(row, dict):
            _put(row.get('buyer'), row.get('sku'), row.get('ts'))

    try:
        with open(cb_path, encoding='utf-8') as f:
            cb = json.loads(f.read())
        buys = cb.get('buys') if isinstance(cb, dict) else None
        if isinstance(buys, dict):
            for buyer, smap in buys.items():
                if not isinstance(smap, dict):
                    continue
                for sku, rows in smap.items():
                    if not isinstance(rows, list):
                        continue
                    for entry in rows:
                        if isinstance(entry, (list, tuple)) and entry:
                            _put(buyer, sku, entry[0])
                        elif isinstance(entry, dict):
                            _put(buyer, sku, entry.get('ts'))
    except (OSError, ValueError):
        pass

    by_digest, by_order = {}, {}
    for co in _read_jsonl_tail_buy(checkouts_path):
        ev = co.get('event')
        raw_b = co.get('buyer')
        b = raw_b.strip() if isinstance(raw_b, str) and raw_b.strip() else None
        if ev == 'issued' and b:
            dig = co.get('digest_hex')
            if isinstance(dig, str) and dig.strip():
                by_digest[dig.strip().lower()] = b
            ord_id = co.get('order')
            if isinstance(ord_id, str) and ord_id.strip():
                by_order[ord_id.strip()] = b
        elif ev == 'settled':
            sb = b
            if not sb:
                dig = co.get('digest_hex') or co.get('checkout_digest_hex')
                if isinstance(dig, str) and dig.strip():
                    sb = by_digest.get(dig.strip().lower())
            if not sb:
                ord_id = co.get('order') or co.get('checkout_order')
                if isinstance(ord_id, str) and ord_id.strip():
                    sb = by_order.get(ord_id.strip())
            if sb:
                _put(sb, co.get('sku'), co.get('ts'))
    for sale in _read_jsonl_tail_buy(sales_path):
        sku = sale.get('sku')
        if not isinstance(sku, str) or not sku.strip():
            continue
        raw_sb = sale.get('buyer')
        buyer = raw_sb.strip() if isinstance(raw_sb, str) and raw_sb.strip() else None
        if not buyer:
            cdig = sale.get('checkout_digest_hex')
            if isinstance(cdig, str) and cdig.strip():
                buyer = by_digest.get(cdig.strip().lower())
        if not buyer:
            cord = sale.get('checkout_order')
            if isinstance(cord, str) and cord.strip():
                buyer = by_order.get(cord.strip())
        if buyer:
            _put(buyer, sku, sale.get('ts'))

    return {k: sorted(v) for k, v in bag.items()}


read_buyer_purchases = _read_buyer_purchases_real


def _fetch_forum_real(base):
    try:
        r = httpx.get(base + '/api/forum', params={'limit': FORUM_LIMIT}, timeout=HTTP_SECS)
        if r.status_code != 200:
            return []
        data = r.json()
        rows = data if isinstance(data, list) else (data.get('posts') if isinstance(data, dict) else [])
        return [p for p in (rows or []) if isinstance(p, dict) and p.get('role') == 'buyer']
    except Exception:
        return []


fetch_forum = _fetch_forum_real


def _missed_clauses(text, is_survey=False):
    s = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not s:
        return []
    if is_survey:
        m = re.search(r'아쉬운\s*(?:점은|건|것은)', s)
        if m:
            s = s[m.start():]
        elif re.search(r'좋은\s*점은|장점은', s):
            m2 = re.search(r'(?:다만|그런데|하지만)\s+', s)
            if m2:
                s = s[m2.start():]
            else:
                return []
    marked = _MD_SENT_END.sub(lambda m: m.group(0).strip() + '\n', s)
    out = []
    for p in marked.split('\n'):
        sub = re.split(r',\s*(?=[가-힣A-Za-z0-9_\-]{2,15}(?:에도|엔|에|는|은))', p)
        out.extend(x.strip() for x in sub if x.strip())
    return out


def _missed_phrases(text, is_survey=False):
    phrases = []
    for cl in _missed_clauses(text, is_survey=is_survey):
        if _MD_SKIP_CLAUSE.search(cl) or not _MD_MISS_CUE.search(cl):
            continue
        cl2 = re.sub(r'대신\s+[^,.!?]{1,30}?(?:권하|추천|내주|주)', '', cl)
        span = _MD_CUE_CUT.sub('', cl2).strip()
        span = _MD_SHOP.sub(' ', span)
        prev = None
        while prev != span:
            prev = span
            span = re.sub(r'^[,·/\s]+', '', span)
            span = _MD_LEAD.sub('', span).strip()
            span = _MD_SHOP.sub(' ', span).strip()
        raw_items = re.split(r'\s*(?:뿐\s*아니라|이랑|랑|하고|,|·|/|\s+및\s+|\s+나\s+)\s*|(?<=[가-힣]{2})(?:와|과)\s+', span)
        for it in raw_items:
            it = it.strip()
            prev2 = None
            while prev2 != it:
                prev2 = it
                it = _MD_LEAD.sub('', it).strip()
                it = _MD_SHOP.sub(' ', it).strip()
                it = re.sub(r'\s+(?:오늘|지금|계속|다|모두|둘\s*다|하나도|재고|물건|상품|품목|제품|쪽|관련)$', '', it).strip()
                if not any(it.endswith(st) for st in _MD_PROTECT_STEM):
                    it = _MD_PART.sub('', it).strip()
            it = re.sub(r'^.*?(?:찾던|찾는|필요한|원하던|요청한|급히|오늘은|오늘|제가|저는)\s+', '', it).strip()
            if not any(it.endswith(st) for st in _MD_PROTECT_STEM):
                it = _MD_PART.sub('', it).strip()
            if not it or it in _MD_GENERIC or len(it) > 36:
                continue
            if len(it) == 1 and it not in _MD_ALONE:
                continue
            if _MD_TRAP_TAIL.search(it):
                continue
            phrases.append(it)
    return phrases


def _match_missed_sku(phrase, cat_items, pc_items, hist, min_net=500, min_shelf=48, min_sales=2):
    ws = _item_words(phrase)
    if not ws:
        return None
    want_small = bool(SMALL.search(phrase))
    want_one = bool(ONE.search(phrase)) and not multi_pack(phrase)
    clean_ws = [w for w in ws if w not in _MD_MOD_STRIP]
    if not clean_ws:
        return None
    if len(clean_ws) == 1 and clean_ws[0] in _MD_GENERIC:
        return None
    toks = [w for w in clean_ws if len(w) >= 2]
    syl = [w for w in clean_ws if len(w) == 1 and w in _MD_ALONE]
    if not toks and not syl:
        return None
    head = clean_ws[-1]
    asked_sizes = {_norm(t[2], t[3]) for t in sizes(re.sub(r'(\d)\s*(?:키로|킬로)', r'\1kg', phrase)) if t[3] not in _MULT}
    fam = lambda k: (k[0], '개') if k[1] in PIECES else k
    cands = []
    for x in cat_items:
        sku = x.get('sku')
        kind = x.get('kind')
        if kind not in ('food', 'goods') or not isinstance(sku, str) or not sku:
            continue
        it = pc_items.get(sku)
        if not isinstance(it, list) or len(it) < 9:
            continue
        msell, mcost, csales = it[5], it[6], it[7]
        if (type(msell) not in (int, float) or type(mcost) not in (int, float)
                or not (math.isfinite(msell) and math.isfinite(mcost) and msell > 0 and mcost > 0)):
            continue
        if type(csales) not in (int, float) or csales < min_sales:
            continue
        sh = x.get('shelf_hours')
        if kind != 'food':
            continue                                    # 12/06 lean: never probe non-food goods via missed_demand (12%/day storage)
        if type(sh) not in (int, float) or not math.isfinite(sh) or sh < min_shelf:
            continue
        net = int(msell * 0.99 - mcost - FEE_UNIT)
        if net < min_net:
            continue
        h = hist.get(sku) if isinstance(hist, dict) else None
        if _high_expiry(h, net, shelf_h=sh):
            continue
        if isinstance(h, dict) and (h.get('bought') or 0) >= 2 and not h.get('sold'):
            continue
        name = str(x.get('name') or '')
        if want_small and not small_pack(name):
            continue
        if want_one and multi_pack(name):
            continue
        if asked_sizes:
            on_name = {fam(k) for k in (pack_of(name)[2] | {_norm(t[2], t[3]) for t in sizes(name) if t[3] not in _MULT})}
            units = {u for _, u in on_name}
            want_sz = {fam(k) for k in asked_sizes if k[1] in ('g', 'ml') or k[1] in _KIND or fam(k)[1] in units}
            if want_sz and not want_sz <= on_name:
                continue
        body = _clean(re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', name[:160]).replace('/', ' '))
        nws = re.findall(r'[가-힣]+|[A-Za-z]{2,}', body)
        if not nws:
            continue
        nws_pairs = nws + [a + b for a, b in zip(nws, nws[1:])]
        if toks:
            head_idx = [i for i, w in enumerate(nws) if (w == head if len(head) == 1 else (w == head or w.endswith(head)))]
            pair_hit = (not head_idx) and len(head) >= 3 and any(w == head or w.endswith(head) for w in nws_pairs[len(nws):])
            if not head_idx and not pair_hit:
                continue
            if head_idx and any(_dish(w) and not (w == '양념' and head in ('된장', '청국장', '고추장', '쌈장', '갈비', '돼지갈비')) for w in nws[head_idx[-1] + 1:]):
                continue
            full_nospace = re.sub(r'\s+', '', _clean(name[:160]))
            if not all(t in full_nospace for t in toks):
                continue
            exact_head = 0 if any(nws[i] == head for i in head_idx) else 1
            cands.append((0 if csales >= 5 else 1, exact_head, -len(toks), -csales, -net, sku, kind, net, name))
        else:
            c = syl[0]
            at = [i for i, w in enumerate(nws) if w == c or w.endswith(c)]
            if not at or any(_dish(w) for w in nws[at[-1] + 1:]):
                continue
            exact = 0 if any(nws[i] == c for i in at) else 1
            cands.append((0 if csales >= 5 else 1, exact, 0, -csales, -net, sku, kind, net, name))
    if not cands:
        return None
    cands.sort()
    b = cands[0]
    return {'sku': b[5], 'kind': b[6], 'net': b[7], 'name': b[8]}


def missed_demand(surveys, forum_posts, cat_items, pc_items, held_ab, held_a, hist, now, skip_skus=(),
                  buyer_purchases=None):
    """Verify and rank recent (LOOKBACK_H) missed items from our own surveys and other shops' buyer forum posts.
    When `buyer_purchases` ({(buyer, sku): [settle_ts, ...]}) is supplied, subtracts forum authors who already
    settled that SKU (settle_ts >= post_ts - SETTLE_PRE_SLACK_S) and drops pure-forum SKUs with 0 unmet demand.
    Returns at most MISSED_MAX compact entries; skips held or already-listed SKUs."""
    if not isinstance(cat_items, list) or not isinstance(pc_items, dict) or not pc_items:
        return []
    held_ab = held_ab if isinstance(held_ab, dict) else {}
    held_a = held_a if isinstance(held_a, dict) else {}
    skip = set(skip_skus or ())
    use_bp = isinstance(buyer_purchases, dict)
    max_ts = float(now) + SETTLE_FUTURE_SKEW_S
    agg = {}
    def _add(rows, is_survey):
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict):
                continue
            ts = r.get('ts')
            if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts):
                continue
            ts_f = float(ts)
            if not 0 <= now - ts_f <= LOOKBACK_H * 3600:
                continue
            if not is_survey and r.get('role') not in (None, 'buyer'):
                continue
            text = r.get('answer') if is_survey else r.get('text')
            if is_survey:
                raw_who = r.get('customer')
                who = raw_who.strip() if isinstance(raw_who, str) and raw_who.strip() else f'?{id(r)}'
            else:
                raw_author = r.get('author')
                if not isinstance(raw_author, str) or not raw_author.strip():
                    continue
                who = raw_author.strip()
            for ph in _missed_phrases(text, is_survey=is_survey):
                m = _match_missed_sku(ph, cat_items, pc_items, hist, min_net=MISSED_MIN_NET, min_shelf=MISSED_MIN_SHELF, min_sales=MISSED_MIN_SALES)
                if not m:
                    continue
                sku = m['sku']
                if sku in skip:
                    continue
                if m['kind'] == 'food' and (held_ab.get(sku) or 0) > 0:
                    continue
                if m['kind'] == 'goods' and ((held_ab.get(sku) or 0) > 0 or (held_a.get(sku) or 0) > 0):
                    continue
                e = agg.setdefault(sku, {'sku': sku, 'name': m['name'][:MISSED_NAME], 'net': m['net'],
                                         'sv': set(), 'fm': {}})
                if is_survey:
                    e['sv'].add(who)
                else:
                    if ts_f > e['fm'].get(who, float('-inf')):
                        e['fm'][who] = ts_f
    _add(surveys, True)
    _add(forum_posts, False)
    out = []
    for e in agg.values():
        sv_set = e['sv']
        fm_map = e['fm']
        if use_bp and fm_map:
            fm_bought = set()
            for who, post_ts in fm_map.items():
                tss = buyer_purchases.get((who, e['sku']))
                if not tss:
                    continue
                thr = post_ts - SETTLE_PRE_SLACK_S
                if any(
                    not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x) and thr <= float(x) <= max_ts
                    for x in tss
                ):
                    fm_bought.add(who)
            fm_unmet = set(fm_map) - fm_bought
            if not sv_set and not fm_unmet:
                continue
            sv_n, fm_u = len(sv_set), len(fm_unmet)
            src = 'survey+forum' if (sv_n and fm_u) else ('survey' if sv_n else 'forum')
            union_n = len(sv_set | fm_unmet)
            row = {
                'sku': e['sku'], 'name': e['name'], 'src': src, 'by': union_n,
                'net': e['net'], 'qty': 1 if src == 'survey' else max(1, min(4, union_n)),
                'forum_demand': len(fm_map), 'forum_bought': len(fm_bought), 'unmet_delta': fm_u,
                '_sv': sv_n,
            }
            if sv_n:
                row['sv_by'] = sv_n
            out.append(row)
        else:
            sv_n, fm_n = len(sv_set), len(fm_map)
            src = 'survey+forum' if (sv_n and fm_n) else ('survey' if sv_n else 'forum')
            out.append({'sku': e['sku'], 'name': e['name'], 'src': src, 'by': len(sv_set | set(fm_map)),
                        'net': e['net'], 'qty': 1, '_sv': sv_n})
    out.sort(key=lambda x: (x['_sv'] == 0, -x['by'], -x['net'], x['sku']))
    return [{k: v for k, v in x.items() if k != '_sv'} for x in out[:MISSED_MAX]]


def margin_answer(foods, inv, now, cat_all=None, base='', kit=None):
    """food_candidates {margin: true}: only margin_picks (owner 12/1 03:22), small, never cut against an ask."""
    try:
        hist = ours(now=now)
    except Exception:
        hist = {}
    try:
        mine = own_sold(now=now)
    except Exception:
        mine = {}
    try:
        bs, pcd = margin_data()
        # review r2 I1: no skip of our own sales - the best picks (쌀 5kg, 흰우유) sold 1-2 with us were cut from both
        # lists (refill keeps 3 in a full answer); goal (13) calls this after the asks / refill buys, and qty = cover -
        # held then counts what those bought. ours_24h is information only
        picks = margin_picks(bs, pcd, {x.get('sku'): x for x in foods}, held_by_sku(inv, now), inv.get('balance'), now,
                             hist if isinstance(hist, dict) else {}, held_ab=held_ab_by_sku(inv, now))
        for x in picks:
            if isinstance(mine, dict) and mine.get(x['sku']):
                x['ours_24h'] = mine[x['sku']]
    except Exception as e:                              # advice only: a bad file shows no picks
        return {'balance': inv.get('balance'), 'restock': inv.get('restock'), 'margin_picks': [],
                'error': type(e).__name__ + ': ' + str(e)[:120]}
    md_extra = {}
    try:
        pc_it = pcd.get('items') if isinstance(pcd, dict) and isinstance(pcd.get('items'), dict) else {}
        if pc_it:
            try:
                sv_r = read_surveys()
            except Exception:
                sv_r = []
            try:
                cached_fm = read_forum_cache(now=now)
                if cached_fm is not None:
                    fm_r = cached_fm
                else:
                    fm_r = ([] if (getattr(kit, 'testing', False) and fetch_forum is _fetch_forum_real)
                            else fetch_forum(base))
            except Exception:
                fm_r = []
            try:
                bp_r = read_buyer_purchases(now=now)
            except Exception:
                bp_r = None
            md_l = missed_demand(sv_r, fm_r, cat_all, pc_it, held_by_sku(inv, now), held_a_by_sku(inv, now),
                                 hist if isinstance(hist, dict) else {}, now,
                                 skip_skus={x['sku'] for x in picks if (x.get('qty') or 0) > 0},
                                 buyer_purchases=bp_r)
            if md_l:
                md_extra = {'missed_demand': md_l}
    except Exception:
        md_extra = {}
    return fit({'balance': inv.get('balance'), 'restock': inv.get('restock'), 'margin_picks_is': PICKS_IS,
                'margin_picks': picks, **md_extra})


def run(args, kit):
    base = kit.market.rstrip('/')
    cat, prices, inv = fetch(base, kit.token('shop'))
    if isinstance(args, dict) and args.get('margin') is True:
        foods = [x for x in cat if isinstance(x, dict) and x.get('kind') == 'food'] if isinstance(cat, list) else []
        return margin_answer(foods, inv if isinstance(inv, dict) else {}, _clock(), cat_all=cat if isinstance(cat, list) else foods, base=base, kit=kit)
    surge = set()
    if isinstance(prices, dict):
        rows = prices.get('surge', [])
        if isinstance(rows, list): surge = {str(x.get('sku')) for x in rows if isinstance(x, dict)}
    foods = [x for x in cat if isinstance(x, dict) and x.get('kind') == 'food'] if isinstance(cat, list) else []
    # 11/27 (purchase-gate-audit D-4, 대표님 최소 기준 "식품만"): every food is a candidate. The six words only order
    # the list (essentials first, as before); they and the old list price > 3,000 cut no longer leave anything out.
    wanted = ('생수', '우유', '두유', '쌀', '계란', '국수', '면', '과일')
    out = []
    for x in foods:
        text = str(x.get('name', '')) + ' ' + str(x.get('category', ''))
        p = x.get('list_price')
        if type(p) not in (int, float) or p <= 0: continue   # no price: the market cannot quote it (buy_food_lot refuses it too)
        out.append({'sku': x.get('sku'), 'name': x.get('name'), 'category': x.get('category'), 'list_price': p, 'shelf_hours': x.get('shelf_hours'), 'surge': str(x.get('sku')) in surge,
                    '_main': any(w in text for w in wanted) and p > 3000})
    # essentials as before (surge last, dearest first); every third row is another food, the market's best sellers first
    sold = market_sold()
    main = sorted((x for x in out if x['_main']), key=lambda x: (x['surge'], -x['list_price']))
    rest = sorted((x for x in out if not x['_main']), key=lambda x: (x['surge'], -sold.get(x['sku'], 0), -x['list_price']))
    mixed = []
    while main or rest:
        mixed += main[:2] + rest[:1]
        main, rest = main[2:], rest[1:]
    out = sorted(mixed, key=lambda x: x['surge'])           # stable: surge stays last
    n_food = len(out)
    for x in out:
        del x['_main']
    inv = inv if isinstance(inv, dict) else {}
    now_t = _clock()
    held = held_by_sku(inv, now_t)
    held_ab = held_ab_by_sku(inv, now_t)
    held_a = held_a_by_sku(inv, now_t)
    names = {x.get('sku'): x.get('name') for x in foods}
    try:
        hist = ours(now=_clock())                       # our 7-day history: ours_7d and the bought_after_ask mark
    except Exception:                                   # information only: a bad log shows none
        hist = {}
    try:
        mine = own_sold(now=_clock())
    except Exception:                                   # refill is advice; a bad file never hides the rest
        mine = {}
    try:
        try:
            met = served(now=_clock())
        except Exception:                               # advice only: an unreadable log meets nothing
            met = {}
        bought = {k: v.get('last') for k, v in hist.items() if isinstance(v, dict)} if isinstance(hist, dict) else {}
        asked = asked_out_of_stock(read_lost(), foods, held, _clock(), market_sold(), met, bought)
    except Exception as e:                              # a bad log line must not hide the catalog
        asked = {'error': type(e).__name__ + ': ' + str(e)[:120]}
    sold_d, pc_d, md_err = None, None, None
    try:
        sold_d, pc_d = margin_data()
    except Exception as e:
        md_err = e
    pc_items = pc_d.get('items') if isinstance(pc_d, dict) and isinstance(pc_d.get('items'), dict) else {}
    shelves = {x.get('sku'): x.get('shelf_hours') for x in foods}
    # refill (review M2): food SKUs of the catalog only; a SKU an asked item lists is marked asked (re-review I-2)
    in_asked = {o.get('sku') for e in (asked if isinstance(asked, list) else []) for o in (e.get('buy_options') or [])}
    asked_q = {}                                        # 안1 r2 (review I1/I2): what the asked rule buys of a SKU (1..4 by customers)
    for e in (asked if isinstance(asked, list) else []):
        if not isinstance(e, dict):
            continue
        n_c = e.get('customers') if type(e.get('customers')) is int else 0
        for o in (e.get('buy_options') or []):
            if isinstance(o, dict) and isinstance(o.get('sku'), str):
                asked_q[o['sku']] = max(asked_q.get(o['sku'], 0), min(4, max(1, n_c)))
    refill_rows = []
    try:
        askers_by = oos_askers(read_lost(), names, now_t)
    except Exception:                                   # advice only: an unreadable log gives no keep_stocked rows
        askers_by = {}
    for k in sorted(set(mine) | {x for x, v in askers_by.items() if v >= KEEP_ASKERS}):
        n = mine.get(k, 0)
        if k not in names or not (n > 0 or askers_by.get(k, 0) >= KEEP_ASKERS):
            continue
        it = pc_items.get(k)
        net = None
        if isinstance(it, list) and len(it) >= 7 and type(it[5]) in (int, float) and type(it[6]) in (int, float):
            if math.isfinite(it[5]) and math.isfinite(it[6]) and it[5] > 0 and it[6] > 0:
                net = int(it[5] * 0.99 - it[6] - FEE_UNIT)
        sh = shelves.get(k)
        if type(sh) not in (int, float) or not math.isfinite(sh):
            sh = it[3] if isinstance(it, list) and len(it) > 3 and type(it[3]) in (int, float) else None
        he = _high_expiry(hist.get(k), net, shelf_h=sh)
        short_24h = type(sh) in (int, float) and math.isfinite(sh) and sh < 48
        long_shelf = type(sh) in (int, float) and math.isfinite(sh) and sh >= 168
        total_cap = _max_held_cap(sh, net)
        ask_n = askers_by.get(k, 0)
        ks = not he and keep_stocked(sh, net, hist.get(k), n, ask_n)
        if not ks and n <= 0:
            continue                                    # asked only, not keep_stocked: the asked list handles it
        if ks:
            total_cap = KEEP_CAP_LONG if sh >= 2 * KEEP_SHELF_H else KEEP_CAP
            cap = KEEP_LOT
        elif he or short_24h or total_cap <= 0:
            cap = 0
        elif long_shelf and ((net is not None and net >= 500) or n >= 20):
            cap = 6
        elif net is not None and net < LOW_MARGIN_NET and n < 20:
            cap = 2
        else:
            cap = 4
        cov = keep_cover(n, hist.get(k), ask_n) if ks else cover(n)
        have_all = held.get(k, 0)
        have_ab = held_ab.get(k, 0)
        room_all = max(0, total_cap - have_all)
        if ks:                                          # C units customers refuse (둥굴레차 "C등급은 구매하지 않을게요")
            room_eff = max(room_all, total_cap // 2 - have_ab)   # never block half the cap of A/B
        elif long_shelf and net is not None and net >= 1500 and have_ab < 4:
            c_over = max(0, have_all - have_ab)
            ab_room = min(2, 4 - have_ab) if c_over >= 10 else max(0, 4 - have_ab)
            room_eff = max(room_all, ab_room)
        else:
            room_eff = room_all
        qty_r = 0 if cap == 0 else max(0, min(cap, room_eff, cov - have_ab))
        if ks and k in asked_q and have_all == 0:       # stock 0: the asked rule buys its part in the same window, not twice
            qty_r = max(0, qty_r - asked_q[k])
        row_r = {'sku': k, 'name': str(names[k] or '')[:30], 'sold_24h': n, 'held': held.get(k, 0),
                 **({'held_ab': held_ab.get(k, 0)} if held_ab.get(k, 0) < held.get(k, 0) else {}),
                 'cover': cov, 'qty': qty_r,
                 **({'net': net} if net is not None else {}),
                 **({'high_expiry': True} if he else {}),
                 **({'asked': True} if k in in_asked else {}),
                 **({'keep_stocked': True, 'askers_24h': ask_n} if ks else {}),
                 **({'asked_qty': asked_q[k]} if ks and k in asked_q and have_all == 0 else {})}
        refill_rows.append(row_r)
    refill = sorted(refill_rows, key=lambda x: (
        x['qty'] == 0,
        -((x['net'] if (x.get('net') or 0) > 0 else 400) * x['sold_24h']
          + (max(x.get('net') or 0, 400) * x.get('askers_24h', 0) if x.get('keep_stocked') else 0)),
        -x['qty'],
        -x['sold_24h'],
    ))[:REFILL_MAX]
    goods_part = {'goods_pick': None}
    try:
        if md_err is not None:
            raise md_err
        gp = []
        gs = {x.get('sku'): x for x in cat if isinstance(x, dict) and x.get('kind') == 'goods'} if isinstance(cat, list) else {}
        lazy = _Lazy(pc_quote)
        if isinstance(sold_d, dict) and sold_d.get('sales'):
            gp = goods_picks(sold_d, pc_d, lazy, gs, held, read_lost(), now_t, hist, held_a=held_a)
            if not gp and lazy.err is not None:
                raise lazy.err
        first_gp = next((x for x in gp if x['qty'] > 0), None)
        goods_part['goods_pick'] = _short_pick(first_gp)
        high_gp = next((x for x in gp if x['qty'] > 0 and x.get('grade_only') == 'A'
                        and (not first_gp or x['sku'] != first_gp['sku'])), None)
        if high_gp is not None:
            goods_part['goods_high_pick'] = _short_pick(high_gp)
        if any(x['held'] > 0 and not x['qty'] for x in gp):
            goods_part['goods_held'] = [x['sku'] for x in gp if x['held'] > 0 and not x['qty']]
        fast = goods_fast_picks(pc_d, lazy, gs, held, hist)   # B1: apart from goods_pick (a TV never hides it)
        if fast:
            goods_part['goods_fast_pick'] = [dict(_short_pick(x), held=x['held'], target=x['target'], fast=True)
                                             for x in fast]
        if not gp and not fast:                         # nothing to say: no room taken from the asks (fit)
            goods_part = {}
    except Exception as e:                              # advice only: a bad file or price_ceiling shows no pick
        goods_part = {'goods_pick': None, 'goods_error': type(e).__name__ + ': ' + str(e)[:120]}
    md_part = {}
    try:
        if pc_items and isinstance(cat, list):
            skip_md = {
                e['buy_options'][0].get('sku')
                for e in (asked if isinstance(asked, list) else [])
                if isinstance(e, dict) and isinstance(e.get('buy_options'), list) and e['buy_options']
                and isinstance(e['buy_options'][0], dict) and e['buy_options'][0].get('sku')
            } | {x['sku'] for x in refill if isinstance(x, dict) and (x.get('qty') or 0) > 0}
            try:
                sv_rows = read_surveys()
            except Exception:
                sv_rows = []
            try:
                cached_fm = read_forum_cache(now=now_t)
                if cached_fm is not None:
                    fm_rows = cached_fm
                else:
                    fm_rows = ([] if (getattr(kit, 'testing', False) and fetch_forum is _fetch_forum_real)
                               else fetch_forum(base))
            except Exception:
                fm_rows = []
            try:
                bp_rows = read_buyer_purchases(now=now_t)
            except Exception:
                bp_rows = None
            md_list = missed_demand(sv_rows, fm_rows, cat, pc_items, held, held_a, hist, now_t,
                                    skip_skus=skip_md, buyer_purchases=bp_rows)
            if md_list:
                md_part = {'missed_demand': md_list}
    except Exception:                                   # advice only: a bad survey/forum read never hides food_candidates
        md_part = {}
    res = fit({'balance': inv.get('balance'), 'restock': inv.get('restock'), 'surge_skus': sorted(surge),
            'inventory_ok': isinstance(inv.get('units'), list),
            'held_units': sum(held.values()), 'held_skus': len(held),
            'note': ('customer_asked_out_of_stock: 최근 %dh 재고 0 식품. buy_options 1~3번째에서 손님이 쓴 것과 같은 식품·규격(두부 한 모≠연두부 5팩)을 '
                     'buy_food_lot으로 먼저 산다(셋 다 다르면 건너뜀). small_pack_asked: 소포장. buy_options 빈 항목(substitutes_refused: 대체품 거부)은 사지 않는다. near: 같을 때만. '
                     '수량: customers 1명 1개, 2명 2개, 3명+ 3~4개(customers 0이면 1개). '
                     'held: 찾은 식품·규격 보유(먼저 판다, 다르면 산다. bought_after_ask: 문의 뒤 산 것), '
                     'held_maybe: 다른 식품일 수 있는 보유(다르면 산다), '
                     'held_not_fit: 다른 규격 보유(맞는 규격 SKU를 산다, 같은 SKU 재매입 근거 아님). '
                     'multi_pack: 낱개 문의에 묶음. not_wanted: 비선호 수. 표시는 매입을 막지 않는다. '
                     'refill: qty(다음 %d시간 cover − held, sold_24h로 직접 빼지 않음, high_expiry 제외)만큼 채움(asked: true 차감). '
                     'keep_stocked: 품절 방지, qty대로(문의 몫 asked_qty 이미 뺌, 최대 12 보유). '
                     'candidates는 카탈로그. 한 창 3품목·품목당 최대 8개(단기 4개)는 최대치이지 채울 목표가 아니다.') % (LOOKBACK_H, COVER_H),
            **goods_part,
            'customer_asked_out_of_stock': asked,
            'refill': refill, **md_part, 'margin_picks_by': MARGIN_HINT,
            'candidates': out[:80], 'food_skus': n_food})
    try:
        with_history(res, hist)
    except Exception:                                   # information only: a bad log shows none
        pass
    return res


OURS_IS = '[매입,판매,만료] 우리 가게 7일 개수. 정보일 뿐 매입 규칙 아님'


def with_history(res, hist, limit=FIT):
    """ours_7d [bought, sold, expired] beside a SKU, only in the room fit() left: review c1130b r1 C1 (315 of 315 live
    answers were at the limit; tags first would have pushed 1-2 asks out of 310). Nothing already kept is cut for it:
    the asks' first options first, then refill, then the other options, each only while the answer stays within limit."""
    if not isinstance(hist, dict) or not hist:
        return res
    size = lambda: len(json.dumps(res, ensure_ascii=False, default=str))
    asked = res.get('customer_asked_out_of_stock')
    asked = [e for e in asked if isinstance(e, dict)] if isinstance(asked, list) else []
    refill = [x for x in res.get('refill') or [] if isinstance(x, dict)]
    opts = lambda e: [o for o in (e.get('buy_options') or []) if isinstance(o, dict)]
    order = [opts(e)[0] for e in asked if opts(e)] + refill + [o for e in asked for o in opts(e)[1:]]
    tagged = False
    for o in order:
        h = hist.get(o.get('sku'))
        if not isinstance(h, dict) or 'ours_7d' in o:
            continue
        if not tagged:
            res['ours_7d_is'] = OURS_IS
            if size() > limit:
                del res['ours_7d_is']
                return res
            tagged = True
        o['ours_7d'] = [h.get('bought', 0), h.get('sold', 0), h.get('expired', 0)]
        if size() > limit:
            del o['ours_7d']
    if tagged and not any('ours_7d' in o for o in order):
        del res['ours_7d_is']
    return res


def fit(res, limit=FIT):
    """The kit cuts a tool result at 6,000 characters, so the end of a long answer was never read (and messages
    that came meanwhile were cut with it: 11/26 10:01 bread, 11:24 rice; the wrapper re-adds those). The answer stays
    under limit: the note is kept and comes first, then the catalog candidates go, then the least asked items; what
    was left out is counted."""
    size = lambda: len(json.dumps(res, ensure_ascii=False, default=str))
    while size() > limit and res.get('candidates'):
        res['candidates'] = res['candidates'][:len(res['candidates']) * 2 // 3]
        res['more_candidates'] = True
    if size() > limit and res.get('margin_picks_by'):
        del res['margin_picks_by']                      # the pointer goes before any refill / asked item (review r1 I1)
    if size() > limit and isinstance(res.get('missed_demand'), list) and len(res['missed_demand']) > 2:
        res['missed_demand'] = res['missed_demand'][:2]  # keep top-2 verified survey/forum misses beside goods_pick
    if size() > limit and isinstance(res.get('refill'), list) and len(res['refill']) > 3:
        res['refill'] = res['refill'][:3]               # review I1: refill gives room before any asked item
    asked = res.get('customer_asked_out_of_stock')
    # v3: the least asked batch ask goes first; at most FRESH_KEEP recent exact-spec asks wait until nothing else is left
    keep = [id(x) for x in (asked if isinstance(asked, list) else [])
            if isinstance(x, dict) and x.get('recent_exact') and not held_first(x)][:FRESH_KEEP]
    while size() > limit and isinstance(asked, list) and asked:
        asked.pop(next((k for k in range(len(asked) - 1, -1, -1) if id(asked[k]) not in keep), len(asked) - 1))
        res['more_asked'] = res.get('more_asked', 0) + 1
    return res
