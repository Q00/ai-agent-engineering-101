"""Handle conditional inventory requests before the seller needs to negotiate."""
import re
from hashlib import sha256
import time
from runpy import run_path

import httpx

previous = run_path('a2a-catalog-runtime/v7-reservation-recovery/logic.py')
base = previous['base']
verify = run_path('a2a-catalog-runtime/v7-reservation-recovery/preflight.py')['verify']

GROUPS = (
    (r'계란', '계란', lambda r: r['sku'] in {'Gab7c8b3d', 'G058ae9cc'}),
    (r'김치', '김치', lambda r: bool(re.search('김치', r['name']))),
    (r'세탁\s*세제', '세탁세제', lambda r: bool(re.search(r'세탁\s*세제', r['name']))),
    (r'치약', '일반 치약', lambda r: bool(re.search('치약', r['name'])) and '교정' not in r['name']),
    (r'칫솔', '일반 칫솔', lambda r: bool(re.search('칫솔', r['name'])) and not re.search('거치대|꽂이', r['name'])),
    (r'보호\s*장갑', '보호장갑', lambda r: bool(re.search(r'보호\s*장갑|작업\s*(?:용\s*)?장갑', r['name']))),
    (r'제습기', '제습기', lambda r: '제습기' in r['name']),
    (r'된장', '소포장 된장', lambda r: '된장' in r['name']),
    (r'오징어', '조리 오징어', lambda r: '오징어' in r['name']),
    (r'캔맥주', '캔맥주', lambda r: '맥주' in r['name']),
    (r'담배', '담배', lambda r: '담배' in r['name']),
    (r'배드민턴\s*라켓', '배드민턴 라켓', lambda r: bool(re.search(r'배드민턴.*라켓', r['name']))),
)
# These stock-first constructions do not authorize a transaction.
CONDITIONAL = re.compile(r'조건\s*괜찮으면')
STOCK_GATE = re.compile(r'재고\s*(?:가\s*)?있으면|살\s*수\s*있는\s*품목|있는\s*것만|있으면[^.!?]{0,90}결제서')
COMMITTED = re.compile(r'살게|사겠|살래|구매\s*확정|결제\s*준비|입금|재전송|재발급|취소|환불|협상')
UNSUPPORTED = re.compile(r'권해|대체품\s*(?:추천|도)|원산지|알레르기|[0-9]+\s*크레딧')
# Handle known stock-first constructions; leave new ambiguous wording to the existing catalog.
STOCK_FIRST = {
    '0236f84af3378286bc0a0097fc721006a76183fab88ad34edc9b13665f5109bf',
    '026d030f0aa5ecb948fb0ccd988e830eec6c51b88dd11249ed0cbf5e4eded49a',
    '223211c14187de8f29bf2624e6f5340b60041e8941a55ae9072d8919863fe153',
    '28a8a0d0ea94daf218dd9a0a4ee3c310a2b3d74caeda2667d1cd69b21835b69b',
    '2adb3a2e70b6886bef0a4a8dbf3741f18502547632981185a27b726e95e66ca1',
    '45acff44bf6b3294d7093386996380191975d5854e32c48dec9e74e5fea93aa6',
    '512ae898964671433cbaa76e9d7be316937f79fd998a3683a6d46e10af424580',
    '6584187b970eea221f97aaeb48bcf58d87d263c64b16eeb45cd67b403d8c1a06',
    '67e1dcf277f643b45a09c1b5883737415017e5ec304b89a152e6f53a0f6fd9e2',
}


def inventory(kit):
    response = httpx.get(kit.market + '/api/inventory',
                         headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=2.4)
    response.raise_for_status()
    return response.json()['units']


def preflight(args, kit):
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path('runtime/v5.2').resolve()))
    from market_kit import jwt_payload

    unit = args.get('unit')
    token = args.get('checkout_jwt')
    try:
        state = base['read']('reservation-state.json')
        entry = state['units'][unit]
        if entry['phase'] not in ('delivery_unknown', 'sent') or unit in state.get('blocked', {}):
            return {'valid': False}
        digest = verify(token, unit, entry, kit.address('shop'), jwt_payload)
        row, = [row for row in inventory(kit) if row['unit'] == unit]
        card, = [p for p in base['read']('card.json')['products'] if p['unit'] == unit]
        payload = jwt_payload(token, kit.address('shop'))
        # Clearing invoices cover exactly one certified unit. Public quantity 0 here means hidden by reservation.
        if (type(args.get('quantity')) is not int or args['quantity'] != 1
                or type(payload.get('quantity', 1)) is not int or payload.get('quantity', 1) != 1 or not row.get('cert') or payload.get('cert') != row['cert']
                or (row['sku'], row['grade']) != (entry['sku'], entry['grade'])
                or (card['sku'], card['grade'], card['price'], card['quantity']) !=
                   (entry['sku'], entry['grade'], entry['price'], 0)
                or (row.get('expires_at') and row['expires_at'] <= time.time())
                or state.get('events', {}).get(unit)
                or any(k in state.get('alerts', {}) for k in ('chain', 'payment:' + unit))):
            return {'valid': False}
        return {'valid': True, 'digest': digest, 'quantity': 1}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, httpx.HTTPError):
        return {'valid': False}


def conditional_stock(args, kit):
    text = args.get('text')
    if (not isinstance(text, str) or not 3 <= len(text) <= 380 or args.get('data')
            or sha256(text.strip().encode()).hexdigest() not in STOCK_FIRST or COMMITTED.search(re.sub(r'안\s*사겠습니다', '', text)) or UNSUPPORTED.search(text)
            or not re.search(r'재고|상품', text)
            or any(COMMITTED.search(turn.get('them', '')) for turn in (args.get('history') or [])[-4:]
                   if isinstance(turn, dict) and isinstance(turn.get('them'), str))):
        return None
    # Only take over checkout wording if there is no explicit purchase commitment.
    conditional = bool(CONDITIONAL.search(text))
    if '결제서' in text and not (conditional or STOCK_GATE.search(text)):
        return None
    if re.search(r'즉석조리식품', text) and not re.search(r'즉석조리식품은[^.]{0,35}찾지\s*않', text):
        return None
    groups = [(name, matches) for pattern, name, matches in GROUPS if re.search(pattern, text)]
    if not groups:
        return None
    try:
        rows = inventory(kit)
        state = base['read']('reservation-state.json')
        reserved = set(state['units']) | set(state.get('blocked', {})) | set(state.get('dirty', {}))
        reserved |= set(base['read']('offers.json')) | set(base['read']('offers.archive.json'))
        card = {p['unit']: p for p in base['read']('card.json')['products']}
        if len({r['unit'] for r in rows}) != len(rows):
            return None
        now = time.time()
        lines, available = [], False
        for name, matches in groups:
            candidates = [r for r in rows if matches(r)]
            eligible = [r for r in candidates if r['unit'] not in reserved
                        and (r.get('expires_at') is None or r['expires_at'] - 3600 > now)]
            if eligible:
                if not conditional or name not in ('계란', '김치'):
                    return None
                available = True
                lines.extend(base['verified_listing'](r, card) for r in eligible)
            elif any(r['unit'] in reserved for r in candidates):
                lines.append(f'{name}: 기존 예약으로 지금 새로 판매 가능한 재고가 없습니다.')
            elif candidates:
                lines.append(f'{name}: 현재 결제서 발급 가능한 재고가 없습니다.')
            else:
                lines.append(f'{name}: 현재 확인된 실재고가 없습니다.')
        if available:
            lines.append('조건이 맞으면 구매할 상품과 수량을 알려주세요.')
        return {'reply': '\n'.join(lines), 'state': 'input_required'}
    except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError):
        return None


def run(args, kit):
    if args.get('mode') == 'preflight':
        return preflight(args, kit)
    try:
        recovery = previous['recovery'](args, base['read'])
    except (OSError, ValueError, KeyError, TypeError):
        recovery = None
    if recovery is not None:
        return recovery
    result = conditional_stock(args, kit)
    return result if result is not None else base['run'](args, kit)
