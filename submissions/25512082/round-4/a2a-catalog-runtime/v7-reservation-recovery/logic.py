"""Read-only recovery routing and the existing direct catalog responses."""
import re
from pathlib import Path
from runpy import run_path

base = run_path('a2a-catalog-runtime/v6-partial-lookup/logic.py')
RETRY = re.compile(r'재발급|재전송|다시\s*(?:보내|구매|결제)|'
                   r'결제서.{0,18}(?:오류|실패|안\s*돼|받지\s*못)|'
                   r'(?:기존|지난|앞서|받은)\s*(?:예약|결제서|주문)')
TARGETS = (
    (re.compile(r'(?:새우.{0,8}낙지|낙지.{0,8}새우).{0,14}볶음밥'), 'G029cc05b'),
    (re.compile(r'새청무\s*쌀'), 'G08f8a849'),
    (re.compile(r'총각김치'), 'G02f9f99c'),
)
ACTIVE = {'held', 'issuing', 'delivery_unknown', 'sent', 'legacy'}


def recovery(args, read):
    text = args.get('text')
    if not isinstance(text, str) or len(text) > 450 or not RETRY.search(text):
        return None
    skus = {sku for pattern, sku in TARGETS if pattern.search(text)}
    if len(skus) != 1:
        return None
    sku, = skus
    state = read('reservation-state.json')
    if any(v.get('sku') == sku and v.get('phase') in ACTIVE for v in state['units'].values()):
        return {'reply': '이 상품에는 기존 예약이 있습니다. 이미 결제서를 받으셨거나 재전송이 필요하다면 최초 구매에 사용한 비공개 주문 대화에서 확인해 주세요. 기존 거래가 확인될 때까지 새 결제서는 발급하지 않습니다.',
                'state': 'input_required'}
    return None


def run(args, kit):
    if args.get('mode') == 'preflight':
        from sys import path
        path.insert(0, str(Path('runtime/v5.2').resolve()))
        from market_kit import jwt_payload
        verify = run_path(str(Path('a2a-catalog-runtime/v7-reservation-recovery/preflight.py')))['verify']
        unit = args.get('unit')
        entry = base['read']('reservation-state.json')['units'].get(unit)
        try:
            digest = verify(args.get('checkout_jwt'), unit, entry, kit.address('shop'), jwt_payload)
        except (ValueError, TypeError, KeyError, AttributeError):
            return {'valid': False}
        return {'valid': True, 'digest': digest}
    try:
        result = recovery(args, base['read'])
    except (OSError, ValueError, KeyError, TypeError):
        result = None
    return result if result is not None else base['run'](args, kit)
