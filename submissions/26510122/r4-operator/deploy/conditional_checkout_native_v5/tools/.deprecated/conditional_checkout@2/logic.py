import base64
from contextlib import closing, contextmanager
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import sys
import time
import unicodedata

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_keys.exceptions import BadSignature

# Wrapper authored by the development model. These pinned files are external dependencies.
PINS = {'dispatcher': '84e0eca3a0211e80772ed78f2ba3c166902ba0125577e7153b06cc5bb13de0cd',
        'price_policy': '6e101702c38d47b3f2c68c860dc0198fd1d7557e311c2753dc4a71fed127118f',
        'fixture': '3583926d5154ede9bbc6330103930967b452c04546a19a6078864abfe931b012'}
ROOT = Path('state/r4-conditional-checkout')
SHOP = 'outseop-r4'
TTL = 90
LIMIT = 2 * 1024 * 1024
SKU = r'[A-Za-z0-9_-]{1,64}'
LITERAL = r'(?<![A-Za-z0-9_-])[FG][0-9a-f]{8}(?![A-Za-z0-9_-])'
CODE = r'[A-Za-z0-9_-]{43}'
IDENTIFIER = r'[A-Za-z0-9_.:-]{1,128}'
QUOTES = re.compile(r'"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’|「[^」\n]*」|『[^』\n]*』|`[^`\n]*`|\x27[^\x27\n]*\x27|^\s*>[^\n]*', re.M)
END = r'(?=\s*(?:[.!?。！？;\n]|$))'
REQUEST = re.compile(r'(?:결제서|결제\s*요청서|결제\s*링크)(?:를|는|도)?\s*(?:부탁(?:드립니다|합니다|해요|해)?|(?:발급|발행|보내|전달)\s*(?:해\s*)?(?:주세요|주십시오|줘|주시기\s*바랍니다|부탁드립니다))' + END + r'|(?:please\s+(?:send|issue)|(?:send|issue)\s+me)\s+(?:me\s+)?(?:a\s+|the\s+)?(?:checkout|payment request)' + END, re.I)
BEFORE = re.compile(r'(?:조건\s*)?확인\s*(?:되기\s*)?전(?:에|에는|까지)?\s*(?:는\s*)?결제(?:는|를)?\s*(?:하지\s*않(?:음|습니다|겠습니다|을게요)|안\s*(?:함|해요|하겠습니다))' + END)
DENIAL = re.compile(r'취소|철회|거절|보류|구매(?:는|를)?\s*(?:안|하지\s*않)|결제(?:는|를)?\s*(?:거부|안\s*(?:함|해|할|하겠)|하지\s*(?:않|말)|할\s*생각\s*없)|(?:발급|발행|보내|전달|요청|부탁)\s*(?:지\s*마|하지\s*마|하지\s*않|안\s*했|할\s*수)|요청(?:한\s*적|은)\s*없|지난\s*(?:주|번|달)|이전에|요청했|부탁했|원했지만|싶었지만|인용|예문|가정|아니요|됐어요|(?:그냥|단순|오직)\s*(?:조회|문의|견적|확인)|(?:조회|문의|견적|확인|가격|상품\s*정보)만|\b(?:cancel|withdraw|decline|quote only|do not|don.t|did not|just checking|example|last week|previously|can i|could i|whether)\b', re.I)
ALTERNATIVE = re.compile(r'제외|빼고|말고|아닌|대신|다른\s*(?:상품|맛)|또는|혹은|아무\s*(?:상품|품목)|\b(?:or|except|instead)\b', re.I)
ALL_IN = re.compile(r'수수료|가스(?:비)?|총액|총\s*비용|총\s*결제|실결제|결제\s*총|배송비|all[ -]?in|\b(?:fees?|gas|total)\b', re.I)
TRIGGER = re.compile(r'확인\s*되면|확인\s*하면|충족\s*(?:되면|하면|될\s*경우)|이면|라면|한다면|다면|(?:하|되|있|없|맞|넘|남으)면|(?<=[가-힣0-9])면(?=\s|[,.;!?]|$)|(?:인|일|할|는)\s*(?:경우|때)|(?:라는\s*)?조건으로|에\s*한해|이어야|해야|\b(?:only if|provided that|as long as|if|unless|must)\b', re.I)
RISK = re.compile(r'재고|품절|in\s+stock|소비\s*기한|유통\s*기한|만료|expiry|expiration|잔여|남은|남아|제조사|제조업체|실물|라벨|표기\s*기한|manufacturer|physical\s*label|낱개|개별\s*포장|소포장|밀봉|individually\s+wrapped|sealed|중량|무게|개수|수량|가격|상품가|정가|판매가|크레딧|\bcredits?\b|\bprice\b|등급|[ABC]\s*급|\bgrade\b|이상|이하|미만|초과|최소|최대|무설탕|당류|나트륨|알레르기|유기농|원산지|\d', re.I)
RESIDUE = re.compile(r'\s+|[,.;:!?。！？·&()/]|그리고|및|모두|각각|조건|기준|충족|확인|상품|제품|정확히|필수|을|를|이|가|은|는|와|과|에|으로|로|\band\b', re.I)
BOOLEANS = {
    'current_stock': r'(?:현재\s*)?(?:재고(?:가)?\s*(?:있음|있)?|in\s+stock)',
    'market_food_expiry': r'(?:시장\s*(?:식품\s*)?)?(?:소비\s*기한|유통\s*기한|만료\s*일자|expiry|expiration)(?:을|이|은)?',
    'individual_wrap': r'(?:낱개\s*포장|개별\s*포장|소포장|밀봉|individually\s+wrapped|sealed)',
    'manufacturer_expiry': r'(?:제조사|제조업체|실물(?:\s*라벨)?|라벨|manufacturer|physical\s*label)\s*(?:소비\s*기한|유통\s*기한|표기\s*기한|만료|expiry|expiration)',
}
QUANTITIES = {
    'remaining_seconds': ({'일': 86400, '시간': 3600, '분': 60, '초': 1, 'days': 86400, 'hours': 3600}, {'gte'}, r'(?:(?:시장\s*)?(?:소비\s*기한|유통\s*기한|만료)\s*)?(?:남은(?:\s*기간)?|잔여(?:\s*기간)?|remaining)?'),
    'listing_weight_g': ({'g': 1, '그램': 1, 'kg': 1000, '킬로그램': 1000}, {'eq', 'gte', 'lte'}, r'(?:상품명\s*표기\s*)?(?:중량|무게)?'),
    'listing_count': ({'개': 1, '입': 1, '팩': 1, '봉': 1, 'piece': 1, 'pieces': 1}, {'eq', 'gte', 'lte'}, r'(?:상품명\s*표기\s*)?(?:개수|수량)?'),
    'price_credits': ({'크레딧': 1, 'credit': 1, 'credits': 1}, {'eq', 'lte'}, r'(?:최종\s*)?(?:상품가|판매가|가격|price)?'),
}
LABELS = {'current_stock': '현재 재고', 'market_food_expiry': '시장 식품 기한', 'remaining_seconds': '시장 기한까지 남은 시간', 'listing_weight_g': '상품명 표기 중량', 'listing_count': '상품명 표기 수량', 'individual_wrap': '개별 포장', 'manufacturer_expiry': '제조사 표시 기한', 'price_credits': '최종 상품가', 'grade': '현재 등급', 'other': '기타 조건'}


class ConditionHold(Exception):
    def __init__(self, reason, report=None, facts=None):
        super().__init__(reason)
        self.reason, self.report, self.facts = reason, report, facts


class Budget:
    def __init__(self):
        self.deadline = time.monotonic() + 12

    def check(self, reserve=0):
        if self.deadline - time.monotonic() <= reserve:
            raise ConditionHold('deadline')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned_imports(include_fixture=False):
    directory = Path('codex-r4').absolute()
    names = ('price_policy', 'dispatcher', 'fixture') if include_fixture else ('price_policy', 'dispatcher')
    if directory.is_symlink():
        raise ConditionHold('source_integrity')
    for name in names:
        path = directory / (name + '.py')
        loaded = sys.modules.get(name)
        if (path.is_symlink() or sha(path.read_bytes()) != PINS[name]
                or path.with_suffix('.pyc').exists() or any(directory.glob('__pycache__/' + name + '.*.pyc'))
                or (loaded is not None and Path(getattr(loaded, '__file__', '')).absolute() != path)):
            raise ConditionHold('source_integrity')
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(directory))
    try:
        modules = tuple(importlib.import_module(name) for name in names)
        if any(Path(module.__file__).absolute() != directory / (name + '.py') for name, module in zip(names, modules)):
            raise ConditionHold('source_integrity')
        return modules
    finally:
        sys.path.pop(0)
        sys.dont_write_bytecode = previous


def matches(pattern, value):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def positive(value):
    return type(value) is int and 0 < value <= 10**12


def validate(args):
    if type(args) is not dict:
        raise ConditionHold('invalid_request')
    if args == {'op': 'prepare'}:
        return
    if set(args) != {'op', 'snapshot', 'text', 'decision', 'broker'} or args['op'] != 'execute':
        raise ConditionHold('invalid_request')
    text, decision, broker = (args[key] for key in ('text', 'decision', 'broker'))
    if not matches(r'[a-f0-9]{64}', args['snapshot']) or type(text) is not str or not text.strip() or len(text) > 4000:
        raise ConditionHold('invalid_request')
    fields = {'right': CODE, 'wait': CODE, 'offer': CODE, 'observation': IDENTIFIER, 'commit': IDENTIFIER, 'requested_sku': SKU}
    if type(broker) is not dict or not broker.keys() <= fields.keys() or any(value is not None and not matches(fields[key], value) for key, value in broker.items()):
        raise ConditionHold('invalid_broker')
    if type(decision) is not dict or set(decision) != {'action', 'item', 'product_span', 'conditions', 'assent_span'}:
        raise ConditionHold('invalid_decision')
    item, conditions = decision['item'], decision['conditions']
    if decision['action'] not in ('conditional_quote', 'hold') or type(conditions) is not list or len(conditions) > 24:
        raise ConditionHold('invalid_decision')
    if item is not None and (type(item) is not dict or set(item) != {'sku', 'grade', 'price_credits'} or not matches(SKU, item['sku']) or item['grade'] not in ('A', 'B', 'C') or not positive(item['price_credits'])):
        raise ConditionHold('invalid_item')
    for key in ('product_span', 'assent_span'):
        if decision[key] is not None and type(decision[key]) is not str:
            raise ConditionHold('invalid_span')
    for condition in conditions:
        if type(condition) is not dict or set(condition) != {'source_span', 'kind', 'operator', 'value'}:
            raise ConditionHold('invalid_condition')
        span, kind, op, value = (condition[key] for key in ('source_span', 'kind', 'operator', 'value'))
        if type(span) is not str or type(kind) is not str or (op is not None and type(op) is not str):
            raise ConditionHold('invalid_condition')
        if not ((kind == 'other' and op is None and value is None)
                or (kind in BOOLEANS and op == 'eq' and value is True)
                or (kind in QUANTITIES and op in QUANTITIES[kind][1] and positive(value))
                or (kind == 'grade' and op == 'eq' and value in ('A', 'B', 'C'))):
            raise ConditionHold('invalid_condition')


def span_at(text, span):
    if not span or not span.strip() or text.count(span) != 1:
        raise ConditionHold('invalid_span')
    start = text.index(span)
    end = start + len(span)
    if any(start < quote.end() and quote.start() < end for quote in QUOTES.finditer(text)):
        raise ConditionHold('quoted_span')
    return start, end


def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def grounded(text, condition):
    span, kind, op, value = (condition[key] for key in ('source_span', 'kind', 'operator', 'value'))
    try:
        location = span_at(text, span)
    except ConditionHold:
        return None
    span = unicodedata.normalize('NFKC', span).strip()
    if kind in BOOLEANS:
        return location if re.fullmatch(BOOLEANS[kind], span, re.I) else None
    if kind == 'grade':
        found = re.fullmatch(r'(?:현재\s*)?(?:등급\s*|grade\s+)?([ABC])(?:\s*급|\s*등급)?', span)
        return location if found and found[1] == value and span != value else None
    if kind not in QUANTITIES:
        return None
    units, _, prefix = QUANTITIES[kind]
    lower, upper = r'최소|적어도|at\s+least', r'최대|at\s+most'
    suffix = '|'.join(sorted(units, key=len, reverse=True))
    found = re.fullmatch(prefix + r'\s*(?P<lead>' + lower + '|' + upper + r')?\s*(?P<number>[0-9]+(?:,[0-9]{3})*)\s*(?P<unit>' + suffix + r')\s*(?P<tail>이상|이하|이내)?', span, re.I)
    if not found or len(found['number']) > 20:
        return None
    lead = (found['lead'] or '').lower()
    gte = bool(re.fullmatch(lower, lead)) or found['tail'] == '이상'
    lte = bool(re.fullmatch(upper, lead)) or found['tail'] in ('이하', '이내')
    actual = int(found['number'].replace(',', '')) * units[found['unit'].lower()]
    return location if not (gte and lte) and op == ('gte' if gte else 'lte' if lte else 'eq') and value == actual else None


def mask(text, spans):
    chars = list(text)
    for left, right in spans:
        chars[left:right] = ' ' * (right - left)
    return ''.join(chars)


def product_target(text, decision, broker, rows):
    item, span = decision['item'], decision['product_span']
    host_sku = broker.get('requested_sku')
    if not item or (host_sku and host_sku != item['sku']) or ALTERNATIVE.search(text):
        raise ConditionHold('item_ambiguous')
    target = item['sku'].casefold()
    explicit = {found.casefold() for found in re.findall(LITERAL, text, re.I)}
    for row in rows:
        if re.search(r'(?<![A-Za-z0-9_-])' + re.escape(row['sku']) + r'(?![A-Za-z0-9_-])', text, re.I):
            explicit.add(row['sku'].casefold())
    if explicit - {target} or any(row['sku'] != item['sku'] and row['name'] and normalized(row['name']) in normalized(text) for row in rows):
        raise ConditionHold('item_ambiguous')
    if span is None and host_sku:
        return None
    start, end = span_at(text, span)
    value = normalized(span)
    if value == target and matches(SKU, span):
        if (start and matches('[A-Za-z0-9_-]', text[start - 1])) or (end < len(text) and matches('[A-Za-z0-9_-]', text[end])):
            raise ConditionHold('item_ambiguous')
        return start, end
    if host_sku and re.fullmatch(r'(?:이|그|해당)\s*(?:상품|제품|품목|거|것)|this\s+(?:one|item)|it', value):
        return start, end
    meaningful = len(re.findall(r'[가-힣]', value)) >= 2 or len(re.findall(r'[a-z0-9]', value)) >= 3
    targets = {row['sku'] for row in rows if row['name'] and value in normalized(row['name'])}
    if not meaningful or targets != {item['sku']} or DENIAL.search(span):
        raise ConditionHold('item_ambiguous')
    return start, end


def assent_gate(text, decision, product, positions):
    left, right = span_at(text, decision['assent_span'])
    if ALL_IN.search(text):
        raise ConditionHold('all_in_unverified')
    before = list(BEFORE.finditer(text))
    current = mask(text, [entry.span() for entry in before])
    if QUOTES.search(text) or DENIAL.search(current):
        raise ConditionHold('assent_unclear')
    requests = list(REQUEST.finditer(current))
    if len(requests) != 1 or not left <= requests[0].start() < requests[0].end() <= right:
        raise ConditionHold('assent_unclear')
    request = requests[0]
    if re.match(r'\s*[?？]', current[request.end():]):
        raise ConditionHold('assent_unclear')
    delimiters = r'[.!?。！？;\n]'
    beginning = max((mark.end() for mark in re.finditer(delimiters, current[:request.start()])), default=0)
    if re.search(r'라고|라는|이라는|문장|표현|해석|할\s*수|가능(?:한지|할까요| 여부)|\b(?:say|said|asking|wonder)\b', current[beginning:request.start()], re.I):
        raise ConditionHold('assent_unclear')
    if any(location is None for location in positions):
        raise ConditionHold('unresolved_condition')
    masked = mask(current, [request.span(), *positions, *([product] if product else [])])
    for entry in TRIGGER.finditer(masked):
        start = max((mark.end() for mark in re.finditer(delimiters, masked[:entry.start()])), default=0)
        prior = TRIGGER.sub(' ', masked[start:entry.start()])
        if not any(start <= begin and end <= entry.start() for begin, end in positions) or RESIDUE.sub('', prior):
            raise ConditionHold('missing_condition')
    if RISK.search(masked) or (before and not positions):
        raise ConditionHold('missing_condition')


@contextmanager
def snapshot_directory(path, create=False):
    absolute = path.absolute()
    if any(part.is_symlink() for part in (absolute, *absolute.parents)):
        raise ConditionHold('snapshot_path')
    if create:
        absolute.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(absolute, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if stat.S_IMODE(os.fstat(fd).st_mode) != 0o700:
            raise ConditionHold('snapshot_permissions')
        yield fd
    finally:
        os.close(fd)


def read_snapshot(fd, key):
    handle = os.open(key + '.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(handle, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > LIMIT:
            raise ConditionHold('snapshot_permissions')
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT or sha(raw) != key:
        raise ConditionHold('snapshot_integrity')
    value = json.loads(raw)
    if canonical(value) != raw:
        raise ConditionHold('snapshot_integrity')
    return value


def save_snapshot(root, value):
    raw = canonical(value)
    if len(raw) > LIMIT:
        raise ConditionHold('snapshot_too_large')
    key, temporary = sha(raw), '.new-' + secrets.token_hex(16)
    with snapshot_directory(root, create=True) as directory:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, key + '.json', src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            except FileExistsError:
                read_snapshot(directory, key)
        finally:
            os.unlink(temporary, dir_fd=directory)
    return key


def check_ttl(snapshot, now):
    if not snapshot['observed_at'] <= now < snapshot['valid_until'] == snapshot['observed_at'] + TTL:
        raise ConditionHold('snapshot_stale')


def load_snapshot(root, key, now):
    try:
        with snapshot_directory(root) as directory:
            snapshot = read_snapshot(directory, key)
    except FileNotFoundError as error:
        raise ConditionHold('snapshot_missing') from error
    check_ttl(snapshot, now)
    return snapshot


def require_ledger(path):
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ConditionHold('ledger_unavailable')


def readonly(path, wallet):
    require_ledger(path)
    db = sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True, timeout=1, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        row = db.execute('SELECT shop,wallet FROM identity WHERE singleton=1').fetchone()
        if not row or tuple(row) != (SHOP, wallet):
            raise ConditionHold('ledger_identity')
        return db
    except BaseException:
        db.close()
        raise


def recover(raw, signature):
    if len(signature) != 65:
        raise ValueError('invalid signature size')
    return Account.recover_message(encode_defunct(primitive=raw), signature=signature).lower()


def expiry_verified(unit, listing, bank, now):
    if unit.get('kind') != 'food' or listing.get('kind') != 'food':
        return False
    certificate = unit.get('cert')
    if type(certificate) is not dict or set(certificate) != {'cert', 'sig'}:
        return False
    body = certificate['cert']
    if type(body) is not dict or set(body) != {'unit', 'sku', 'shop', 'kind', 'supplied_at', 'expires_at', 'grade'}:
        return False
    supplied, expires = unit.get('supplied_at'), body['expires_at']
    if (body['unit'] != unit.get('unit') or body['sku'] != unit.get('sku') or listing['sku'] != unit.get('sku')
            or body['shop'] != SHOP or body['kind'] != 'food' or not positive(expires) or expires != unit.get('expires_at') or expires <= now
            or type(supplied) not in (int, float) or not 0 < supplied <= now or not positive(body['supplied_at'])
            or int(supplied) != body['supplied_at'] or type(certificate['sig']) is not str):
        return False
    try:
        return recover(canonical(body), base64.b64decode(certificate['sig'], validate=True)) == bank
    except (ValueError, BadSignature):
        return False


def chain_terms(core, chain):
    if type(chain) is not dict or chain.get('rpc') != core.RPC or chain.get('chain_id') != 450815 or not core.address(chain.get('market_address')):
        raise ConditionHold('chain_unverified')
    return (core.whole(chain.get('credit_wei'), 1, 10**18), core.whole(chain.get('market_fee_bps'), 0, 9999),
            core.whole(chain.get('network_fee_credits')), core.address(chain['market_address']))


def sources(market, budget):
    budget.check()
    units = market.inventory()
    budget.check()
    catalog = market.get('/api/catalog')
    budget.check()
    chain = market.get('/api/chain')
    budget.check()
    return units, catalog, chain


def rows_for(core, policy, db, source, now, budget, replay_unit=None):
    units, catalog, chain = source
    _, bps, network, bank = chain_terms(core, chain)
    if type(catalog) is not list or len(catalog) > 10000:
        raise ConditionHold('catalog_unverified')
    listings = {}
    for listing in catalog:
        if type(listing) is not dict or not matches(SKU, listing.get('sku')) or listing['sku'] in listings:
            raise ConditionHold('catalog_unverified')
        listings[listing['sku']] = listing
    current = policy.current(now)
    room = policy.room(db, current)
    seen = set()
    for unit in core.usable_units(units, now):
        budget.check()
        identifier = unit['unit']
        if identifier in seen:
            raise ConditionHold('inventory_unverified')
        seen.add(identifier)
        if identifier != replay_unit and (core.reserved_pending(db, identifier) or core.pinned(db, identifier)):
            continue
        listing = listings.get(unit['sku'])
        if (not listing or listing.get('kind') not in ('food', 'goods') or listing['kind'] != unit.get('kind')
                or type(listing.get('list_price')) is not int or listing['list_price'] != unit['list_price']):
            continue
        bounds = core.price_terms(unit, bps, network, policy.per_deal(unit['cost'], room, current))
        if not bounds:
            continue
        price = core.preferred_sale_price(unit, bounds, bps, network, launch=bool(current))
        if price < bounds[1]:
            continue
        yield unit, {'sku': unit['sku'], 'name': core.public_product_name(listing.get('name')), 'grade': unit['grade'],
                     'price_credits': price, 'min_price_credits': bounds[1], 'kind': listing['kind'],
                     'expires_at': unit.get('expires_at'), 'food_expiry_verified': expiry_verified(unit, listing, bank, now)}


def row_key(row):
    return row['sku'], row['grade'], row['price_credits']


def prepare(core, policy, market, path, root, clock, budget):
    with closing(readonly(path, market.wallet)) as db:
        source = sources(market, budget)
        now = clock()
        available, grouped = {}, {}
        for unit, row in rows_for(core, policy, db, source, now, budget):
            available[unit['unit']] = row
            key = row_key(row)
            prior = grouped.get(key)
            if prior:
                expiries = prior['expires_at'], row['expires_at']
                row = dict(row, min_price_credits=min(prior['min_price_credits'], row['min_price_credits']),
                           expires_at=min(expiries) if None not in expiries else None,
                           food_expiry_verified=prior['food_expiry_verified'] and row['food_expiry_verified'])
            grouped[key] = row
    rows = [grouped[key] for key in sorted(grouped)]
    observed = int(now)
    snapshot = {'shop': SHOP, 'wallet': market.wallet, 'observed_at': observed, 'valid_until': observed + TTL,
                'inventory': source[0], 'catalog': source[1], 'chain': source[2], 'available': available, 'rows': rows}
    budget.check()
    key = save_snapshot(root, snapshot)
    budget.check()
    return {'status': 'prepared', 'snapshot': key, 'observed_at': observed, 'valid_until': observed + TTL,
            'rows': rows, 'payment_request': {'status': 'not_issued'}}


def facts_for(row, now, price=None):
    facts = {'sku': row['sku'], 'name': row['name'], 'kind': row['kind'], 'grade': row['grade'], 'current_stock': True}
    for key, suffix in (('listing_weight_g', r'g\b|그램'), ('listing_count', r'개|입')):
        values = {int(value) for value in re.findall(r'(?<![\d.,])([1-9][0-9]{0,8})\s*(?:' + suffix + r')(?![A-Za-z0-9])', row['name'] or '', re.I)}
        if len(values) == 1:
            facts[key] = values.pop()
    if row['food_expiry_verified']:
        facts.update(market_food_expiry=True, expires_at=row['expires_at'], remaining_seconds=int(row['expires_at'] - now))
    if price is not None:
        facts['price_credits'] = price
    return facts


def report_for(conditions, positions, facts):
    result = []
    for index, (condition, position) in enumerate(zip(conditions, positions)):
        kind, op, value = (condition[key] for key in ('kind', 'operator', 'value'))
        actual = facts.get(kind)
        verified = position is not None and actual is not None and (actual == value if op == 'eq' else actual >= value if op == 'gte' else actual <= value if op == 'lte' else False)
        result.append({'index': index, 'kind': kind, 'status': 'verified' if verified else 'unknown'})
    return result


def passes(report, unsigned=False):
    return all(entry['status'] == 'verified' or (unsigned and entry['kind'] == 'price_credits') for entry in report)


def compatible(row, item):
    return (row['sku'], row['grade']) == (item['sku'], item['grade']) and row['min_price_credits'] <= item['price_credits'] <= row['price_credits']


def jwt_part(part):
    if not matches(r'[A-Za-z0-9_-]+', part):
        raise ValueError('invalid JWT segment')
    raw = base64.urlsafe_b64decode(part + '=' * (-len(part) % 4))
    if base64.urlsafe_b64encode(raw).rstrip(b'=').decode() != part:
        raise ValueError('noncanonical JWT segment')
    return raw


def verified_jwt(token, wallet, expected=None):
    try:
        if type(token) is not str or len(token) > 32768:
            raise ValueError('invalid JWT')
        head, body, signature = token.split('.')
        if jwt_part(head) != canonical({'alg': 'EIP191', 'typ': 'JWT'}):
            raise ValueError('invalid JWT header')
        raw = jwt_part(body)
        payload = json.loads(raw)
        if type(payload) is not dict or raw != canonical(payload) or (expected is not None and raw != expected):
            raise ValueError('wrong JWT payload')
        if recover((head + '.' + body).encode('ascii'), jwt_part(signature)) != wallet:
            raise ValueError('wrong JWT signer')
        return payload
    except (ValueError, BadSignature, TypeError, RecursionError) as error:
        raise ConditionHold('invalid_checkout_signature') from error


class SigningProxy:
    def __init__(self, market):
        self.market = market
        self.signed = None

    def sign(self, value, role):
        if role == 'shop' and type(value) is dict and value.get('type') == 'wait_voucher':
            raise ConditionHold('queue_or_reservation')
        raise ConditionHold('unexpected_signature')

    def sign_jwt(self, payload, role):
        guard = self.market
        if role != 'shop' or guard.replay is not None or self.signed is not None:
            raise ConditionHold('unexpected_signature')
        _, report, facts = guard.fresh(payload)
        expected = canonical(payload)
        guard.budget.check(3)
        check_ttl(guard.snapshot, guard.clock())
        token = guard.real.kit.sign_jwt(payload, role)
        verified_jwt(token, guard.real.wallet, expected)
        if canonical(payload) != expected:
            raise ConditionHold('invalid_checkout_signature')
        self.signed = token, report, facts
        return token


class FilteredMarket:
    def __init__(self, core, policy, db, real, snapshot, item, conditions, positions, clock, budget, request, replay=None):
        self.core, self.policy, self.db, self.real = core, policy, db, real
        self.snapshot, self.item, self.conditions, self.positions = snapshot, item, conditions, positions
        self.clock, self.budget, self.request, self.replay = clock, budget, request, replay
        self.kit = SigningProxy(self)
        self.prepared_chain = chain_terms(core, snapshot['chain'])
        self.originals = {unit['unit']: unit for unit in snapshot['inventory'] if type(unit) is dict and 'unit' in unit}
        self.replay_evidence = None

    def __getattr__(self, name):
        return getattr(self.real, name)

    def chain(self):
        self.budget.check()
        terms = self.real.chain()
        if terms != self.prepared_chain:
            raise ConditionHold('chain_changed')
        self.budget.check()
        return terms

    def inventory(self):
        units, report, facts = self.fresh(self.replay, replay=self.replay is not None)
        if self.replay is not None:
            self.replay_evidence = report, facts
        return units

    def fresh(self, payload=None, replay=False):
        if payload is not None and (payload.get('shop') != SHOP or payload.get('shop_url') != self.real.shop_url
                or payload.get('item') != self.item['sku'] or payload.get('claim') != self.item['grade']
                or not positive(payload.get('price')) or payload['price'] > self.item['price_credits']
                or not matches(SKU, payload.get('id')) or not matches(SKU, payload.get('unit'))):
            raise ConditionHold('checkout_payload_mismatch')
        source = sources(self.real, self.budget)
        now = self.clock()
        check_ttl(self.snapshot, now)
        if chain_terms(self.core, source[2]) != self.prepared_chain:
            raise ConditionHold('chain_changed')
        rows = list(rows_for(self.core, self.policy, self.db, source, now, self.budget, payload['unit'] if replay else None))
        product_target(*self.request, [row for _, row in rows])
        admitted, facts = [], []
        report = report_for(self.conditions, self.positions, {})
        for unit, row in rows:
            if row['sku'] != self.item['sku'] or (payload is not None and unit['unit'] != payload['unit']):
                continue
            observed = facts_for(row, now)
            if not facts:
                facts, report = [observed], report_for(self.conditions, self.positions, observed)
            original = self.originals.get(unit['unit'])
            prepared = self.snapshot['available'].get(unit['unit'])
            fields = ('sku', 'kind', 'grade', 'cost', 'list_price', 'supplied_at', 'expires_at', 'cert')
            if (not original or not prepared or not compatible(prepared, self.item) or not compatible(row, self.item)
                    or row_key(prepared) != row_key(row) or prepared['name'] != row['name']
                    or any(original.get(key) != unit.get(key) for key in fields)):
                continue
            if payload is not None and payload.get('cert') != unit['cert']:
                continue
            if replay:
                issued = self.core.one(self.db, "SELECT id,price,grade FROM sale WHERE unit=? AND status='issued'", unit['unit'])
                if not issued or tuple(issued) != (payload['id'], payload['price'], payload['claim']):
                    continue
            proven = facts_for(row, now, payload['price'] if payload is not None else None)
            checked = report_for(self.conditions, self.positions, proven)
            if not admitted:
                report, facts = checked, [observed]
            if passes(checked, unsigned=payload is None):
                admitted.append(unit)
                if payload is not None:
                    report, facts = checked, [proven]
                    break
        if not admitted:
            raise ConditionHold('fresh_proof_missing', report, facts)
        self.budget.check()
        return admitted, report, facts


def evidence_text(report, facts):
    pieces = [LABELS[entry['kind']] + (' 확인' if entry['status'] == 'verified' else ' 확인 불가') for entry in report]
    for fact in facts:
        pieces.append(f"{fact['sku']} {fact['grade']}급")
        for key, suffix in (('listing_weight_g', 'g'), ('listing_count', '개'), ('remaining_seconds', '초'), ('price_credits', ' credits')):
            if key in fact:
                pieces.append(f'{LABELS[key]} {fact[key]:,}{suffix}')
    return ' ' + ', '.join(pieces) + '.' if pieces else ''


def held(core, failure):
    report, facts = failure.report or [], failure.facts or []
    data = {'status': 'held', 'reason': failure.reason, 'condition_report': report, 'verified_facts': facts,
            'payment_request': {'status': 'not_issued'}}
    reasons = {'model_hold': '요청 조건을 검토했습니다.', 'assent_unclear': '현재 결제서 발급 요청을 확인하지 못했습니다.',
               'item_ambiguous': '요청 상품을 하나로 확인하지 못했습니다.', 'missing_condition': '확인이 필요한 조건이 원문에 남아 있습니다.',
               'unresolved_condition': '조건에 대응하는 증빙을 확인하지 못했습니다.', 'all_in_unverified': '수수료와 가스를 포함한 총비용을 확인할 수 없습니다.',
               'fresh_proof_missing': '현재 재고에서 요청 조건에 맞는 증빙을 확인하지 못했습니다.',
               'queue_or_reservation': '앞선 예약이나 대기 순서를 확인했습니다.', 'snapshot_stale': '재고와 가격 확인 시간이 지났습니다.',
               'invalid_checkout_signature': '결제서 서명을 검증하지 못했습니다.', 'deadline': '검증 시간이 지났습니다.'}
    reply = reasons.get(failure.reason, '요청 또는 시장 증빙을 확인하지 못했습니다.')
    reply += ' 결제서를 발급하지 않았습니다.' + evidence_text(report, facts)
    response = core.respond(reply, data) if core else {'reply': reply, 'data': data, 'state': 'completed'}
    return dict(response, **data)


def read_evidence(core, policy, market, path, snapshot, item, conditions, positions, clock, budget):
    with closing(readonly(path, market.wallet)) as db:
        source = sources(market, budget)
        now = clock()
        check_ttl(snapshot, now)
        if chain_terms(core, source[2]) != chain_terms(core, snapshot['chain']):
            raise ConditionHold('chain_changed')
        rows = [row for _, row in rows_for(core, policy, db, source, now, budget)]
    candidates = [facts_for(row, now) for row in rows if item and row['sku'] == item['sku']]
    fact = next((entry for entry in candidates if entry['grade'] == item['grade']), candidates[0] if candidates else {})
    return rows, report_for(conditions, positions, fact), [fact] if fact else []


def execute_checkout(core, policy, market, path, root, clock, budget, args):
    text, decision, broker = (args[key] for key in ('text', 'decision', 'broker'))
    item, conditions = decision['item'], decision['conditions']
    positions = [grounded(text, condition) for condition in conditions]
    report, facts = report_for(conditions, positions, {}), []
    try:
        snapshot = load_snapshot(root, args['snapshot'], clock())
        if (snapshot['shop'], snapshot['wallet']) != (SHOP, market.wallet):
            raise ConditionHold('snapshot_identity')
        current, report, facts = read_evidence(core, policy, market, path, snapshot, item, conditions, positions, clock, budget)
        request = text, decision, broker
        if decision['action'] == 'hold':
            if item:
                try:
                    product_target(*request, current)
                except ConditionHold:
                    report, facts = report_for(conditions, positions, {}), []
            raise ConditionHold('model_hold', report, facts)
        product = product_target(*request, snapshot['rows'])
        assent_gate(text, decision, product, positions)
        if not any(compatible(row, item) for row in snapshot['rows']):
            raise ConditionHold('item_not_prepared')
        if not passes(report, unsigned=True) and facts:
            raise ConditionHold('fresh_proof_missing', report, facts)
        budget.check(3)
        require_ledger(path)
        with closing(core.open_db(path, market.wallet)) as db:
            if not core.reconcile(db, market, clock()):
                raise ConditionHold('reconciliation_pending')
            budget.check(3)
            owner = core.key_of(broker.get('right'))
            existing = core.one(db, "SELECT id,jwt FROM sale WHERE owner=? AND sku=? AND status='issued' ORDER BY created DESC LIMIT 1", owner, item['sku']) if owner else None
            replay = verified_jwt(existing['jwt'], market.wallet) if existing else None
            if replay is not None and replay.get('id') != existing['id']:
                raise ConditionHold('checkout_payload_mismatch')
            guard = FilteredMarket(core, policy, db, market, snapshot, item, conditions, positions, clock, budget, request, replay)
            _, report, facts = guard.fresh(replay, replay=replay is not None)
            budget.check(3)
            result = core.checkout(db, guard, item['sku'], broker.get('right'), broker.get('wait'), clock(),
                                   broker.get('observation'), proposed=item['price_credits'], commit=broker.get('commit'), offer_code=broker.get('offer'))
            original = result.get('data') or {}
            token = original.get('checkout_jwt')
            if existing and token == existing['jwt'] and guard.replay_evidence is not None:
                report, facts = guard.replay_evidence
            elif guard.kit.signed is not None:
                if token != guard.kit.signed[0]:
                    raise RuntimeError('pinned issuer returned a different token after signing')
                _, report, facts = guard.kit.signed
            else:
                raise ConditionHold(result.get('outcome') or 'checkout_unavailable')
        data = dict(original, condition_report=report, verified_facts=facts, payment_request={'status': 'issued'})
        return dict(core.respond(result['reply'] + evidence_text(report, facts), data), status='issued',
                    condition_report=report, verified_facts=facts, payment_request=data['payment_request'])
    except ConditionHold as error:
        raise ConditionHold(error.reason, report if error.report is None else error.report, facts if error.facts is None else error.facts) from error


def run(args, kit):
    budget, core = Budget(), None
    try:
        validate(args)
        policy, core = pinned_imports()
        if kit.testing:
            market = kit.fixture_market(kit)
            path, root = kit.fixture_paths
            clock = kit.fixture_clock
        else:
            market = core.Market(kit)
            path, root, clock = core.DB, ROOT, time.time
        market.deadline = min(market.deadline, budget.deadline)
        budget.check()
        if args['op'] == 'prepare':
            return prepare(core, policy, market, path, root, clock, budget)
        return execute_checkout(core, policy, market, path, root, clock, budget, args)
    except ConditionHold as error:
        return held(core, error)
    except (OSError, sqlite3.Error, httpx.HTTPError, json.JSONDecodeError):
        return held(core, ConditionHold('market_or_storage_unavailable'))
    except Exception as error:
        if core is not None and isinstance(error, core.Unavailable):
            return held(core, ConditionHold('market_facts_unavailable'))
        raise
