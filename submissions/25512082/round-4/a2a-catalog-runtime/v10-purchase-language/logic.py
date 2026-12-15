"""Qualify a purchase against exact stock before the seller handles checkout."""
import re
import time
from runpy import run_path

import httpx

prior = run_path('a2a-catalog-runtime/v8-stock-conditional/logic.py')
catalog = prior['base']
PRODUCTS = (*catalog['ITEMS'],
            (r'새청무\s*쌀(?:\s*5\s*kg)?', '새청무쌀', 'G08f8a849'))
INTENT = re.compile(r'구매(?:\s*(?:확정|할게요|하겠습니다|원합니다|하고\s*싶어요))?|'
                    r'주문(?:할게요|하겠습니다)?|살게요|사겠습니다|사고\s*싶어요|'
                    r'결제서|재발급|재전송')
READY = re.compile(r'바로\s*결제|즉시\s*결제|결제\s*준비\s*(?:완료|됐)')
RETRY = prior['previous']['RETRY']
NATURAL_OFFER = re.compile(
    r'^(?:네[, ]+|그\s+)?(?:[가-힣\d ]{0,45})'
    r'(?P<product>씻어나온\s*쌀\s*5\s*kg|총각김치\s*2\s*kg|유정란\s*20\s*구)'
    r'(?P<terms>[^!?]{0,110})$',
    flags=re.I,
)
NATURAL_FILL = re.compile(
    r'안내해\s*주신|말씀하신|이\s*상품에\s*맞는|해당\s*상품의|'
    r'지금\s*재고\s*다시\s*확인하고|남은\s*소비기한|기한|'
    r'상등급|한\s*개|바로|발급해|준비해|보내|주신|정확히|이\s*조건으로|조건으로|으로'
)
PRODUCT_ALIASES = (
    (r'씻어나온\s*쌀', 'G0467ce40'),
    (r'총각김치', 'G02f9f99c'),
    (r'유정란', 'Gab7c8b3d'),
)

PRICE = re.compile(r'(?<![\d,])([0-9][0-9,]*)\s*크레딧')
GRADE = re.compile(r'(?<![A-Z])([ABC])\s*등급')
QUANTITY = re.compile(r'(?<![\d.,])([0-9]+)\s*(?:개|세트)(?=\b|[을를만은는])')
UNRECOGNIZED = re.compile(r'취소|환불|입금했|입금 완료|할인|깎|말고|빼고|다른|아니면|'
                          r'또는|이거나|없으면|보다|이하|미만|최대|예산')
FILL = re.compile(r'안녕하세요|부탁드려요|부탁드립니다|주세요|부탁해요|부탁|상품|'
                  r'가격|조건|확인|가능|이면|있는|있나요|있으면|같은|다시|기존|앞서|정확한|'
                  r'유효한|서명된|할게요|하겠습니다|괜찮습니다|원해요|보내|'
                  r'로|을|를|은|는|과|에|이|가|도|줘|요|합니다')


def natural_offer(text):
    match = NATURAL_OFFER.fullmatch(text.strip())
    if not match or not INTENT.search(text) or UNRECOGNIZED.search(text):
        return None
    sku = next(sku for pattern, sku in PRODUCT_ALIASES if re.search(pattern, match['product']))
    prefix = text.strip()[:match.start('product')]
    # Only tolerate product labels and greetings before the exact product.
    prefix = re.sub(r'한계란|난각번호\s*1번|무항생제|계란|네|그|햅쌀|2026년|[\s,]+', '', prefix)
    if prefix:
        return None
    rest = match['terms']
    money = re.findall(r'(?<![\d,])([0-9][0-9,]*)\s*(크레딧|원)', rest)
    grades = GRADE.findall(rest)
    normalized = re.sub(r'한\s*개', '1개', rest)
    counts = QUANTITY.findall(normalized)
    if max(len(money), len(grades), len(counts)) > 1:
        return None
    residue = re.sub(r'[0-9][0-9,]*\s*(?:크레딧|원)', '', normalized)
    residue = QUANTITY.sub('', GRADE.sub('', residue))
    residue = FILL.sub('', NATURAL_FILL.sub('', INTENT.sub('', READY.sub('', residue))))
    if re.sub(r'[\s.,!?·/]+', '', residue):
        return None
    return {'sku': sku, 'price': int(money[0][0].replace(',', '')) if money else None,
            'grade': grades[0] if grades else None, 'quantity': int(counts[0]) if counts else None,
            'ready': bool(READY.search(text) and money and money[0][1] == '크레딧' and '기한' not in text),
            'retry': bool(RETRY.search(text))}

def purchase_request(args):
    text, data = args.get('text'), args.get('data')
    if isinstance(data, dict) and set(data) == {'purchase'}:
        purchase = data['purchase']
        if not isinstance(purchase, dict) or not set(purchase) <= {'sku', 'price', 'grade', 'quantity', 'ready', 'retry'}:
            return None
        if not any(purchase.get('sku') == item[2] for item in PRODUCTS):
            return None
        if 'ready' in purchase and type(purchase['ready']) is not bool:
            return None
        if 'retry' in purchase and type(purchase['retry']) is not bool:
            return None
        quote = {k: purchase.get(k) for k in ('sku', 'price', 'grade', 'quantity', 'ready', 'retry')}
        if (quote['price'] is not None and (type(quote['price']) is not int or quote['price'] <= 0)
                or quote['grade'] not in (None, 'A', 'B', 'C')
                or quote['quantity'] is not None and (type(quote['quantity']) is not int or quote['quantity'] <= 0)):
            return None
        return quote
    if data or not isinstance(text, str) or not 3 <= len(text) <= 180 or not INTENT.search(text) or UNRECOGNIZED.search(text):
        return None
    # A repeated request with the known bundle price is routed only if an existing reservation matches.
    quoted_prices = re.findall(r'(?<![\d,])([0-9][0-9,]*)\s*(?:원|크레딧)', text)
    if (re.search(r'아까\s*말씀(?:드린|하신)|기존\s*(?:주문|예약)', text)
            and re.search(r'볶음밥\s*(?:1\s*세트|10\s*봉)', text)
            and len(quoted_prices) == 1
            and not re.search(r'장갑|세제|계란|김치|쌀|햄야채', text)):
        return {'sku': 'G029cc05b', 'price': int(quoted_prices[0].replace(',', '')), 'grade': None,
                'quantity': None, 'ready': False, 'retry': True}
    # The old loose 볶음밥 alias is fine for discovery, but not exact purchase matching.
    if '볶음밥' in text and not re.search(r'(?:새우.{0,8}낙지|낙지.{0,8}새우).{0,10}볶음밥', text):
        return None
    matches = [(pattern, sku) for pattern, _, sku in PRODUCTS if re.search(pattern, text, flags=re.I)]
    if len(matches) != 1:
        return natural_offer(text) if not matches else None
    pattern, sku = matches[0]
    rest = re.sub(pattern, ' ', text, flags=re.I)
    prices, grades, counts = PRICE.findall(rest), GRADE.findall(rest), QUANTITY.findall(rest)
    if max(len(prices), len(grades), len(counts)) > 1:
        return None
    residue = QUANTITY.sub('', GRADE.sub('', PRICE.sub('', rest)))
    residue = INTENT.sub('', READY.sub('', residue))
    if re.sub(r'[\s.,!?·/]+', '', FILL.sub('', residue)) or not matches:
        return natural_offer(text)
    return {'sku': sku, 'price': int(prices[0].replace(',', '')) if prices else None,
            'grade': grades[0] if grades else None, 'quantity': int(counts[0]) if counts else None,
            'ready': bool(READY.search(text)), 'retry': bool(RETRY.search(text))}


def respond(args, kit):
    request = purchase_request(args)
    if request is None:
        return prior['run'](args, kit)
    sku = request['sku']
    try:
        state = catalog['read']('reservation-state.json')
        active = {unit for unit, entry in state['units'].items()
                  if entry.get('phase') in prior['previous']['ACTIVE']}
        if request['retry']:
            if any(unit in active and entry.get('sku') == sku and
                   (request['price'] is None or entry.get('price') == request['price'])
                   for unit, entry in state['units'].items()):
                return {'reply': '이 상품에는 기존 예약이 있습니다. 같은 구매 건이라면 최초 주문 대화에서 재확인을 요청해 주세요. 새 예약이나 신규 결제서는 만들지 않았습니다.',
                        'state': 'input_required'}
            return {'defer': True}
        rows = prior['inventory'](kit)
        matching = [r for r in rows if r['sku'] == sku]
        if len({r['unit'] for r in matching}) != len(matching):
            raise ValueError('duplicate authenticated units')
        excluded = active | set(state.get('blocked', {})) | set(state.get('dirty', {}))
        excluded |= set(catalog['read']('offers.json')) | set(catalog['read']('offers.archive.json'))
        card_rows = catalog['read']('card.json')['products']
        cards = {p['unit']: p for p in card_rows}
        if len(cards) != len(card_rows):
            raise ValueError('duplicate public units')
        now = time.time()
        eligible = [r for r in matching if r['unit'] not in excluded and
                    (r.get('expires_at') is None or r['expires_at'] - 3600 > now)]
        if not eligible:
            if any(r['unit'] in active for r in matching):
                reply = '실재고는 기존 예약 중입니다. 같은 구매 건이면 최초 주문 대화에서 재확인을 요청해 주세요.'
            elif matching:
                reply = '실재고는 확인했지만 지금 신규 결제서를 발급할 수 있는 수량은 없습니다.'
            else:
                reply = '현재 해당 상품의 실재고가 확인되지 않습니다.'
            return {'reply': reply, 'state': 'input_required'}
        # The catalog validates grade, SKU, price, and public quantity against authenticated inventory.
        details = [(r, catalog['verified_listing'](r, cards)) for r in eligible]
        exact = [r for r, _ in details if (r['grade'], cards[r['unit']]['price']) ==
                 (request['grade'], request['price'])]
        if len(exact) == 1 and request['quantity'] == 1 and request['ready']:
            # Public A2A claims and a price echo are not a buyer credential.
            return {'defer': True}
        lines = [s for _, s in details[:4]]
        if request['quantity'] is not None and request['quantity'] > len(eligible):
            lines.append(f"현재 확인한 판매 가능 수량은 {len(eligible)}개입니다.")
        if len(exact) == 1 and request['quantity'] == 1:
            lines.append('이 조건으로 바로 결제 가능하신지만 알려주세요.')
        else:
            lines.append('원하시는 등급·가격과 구매 수량, 바로 결제 가능한지 알려주세요.')
        return {'reply': '\n'.join(lines), 'state': 'input_required'}
    except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError):
        return {'reply': '현재 상품이나 주문 조건을 확인하지 못했습니다. 잠시 후 같은 대화에서 다시 문의해 주세요.',
                'state': 'input_required'}


def run(args, kit):
    if args.get('mode') == 'preflight':
        return prior['preflight'](args, kit)
    return respond(args, kit)
