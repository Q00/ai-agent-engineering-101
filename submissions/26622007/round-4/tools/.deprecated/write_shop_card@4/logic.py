"""write_shop_card: the Agent Card with the fixed shop name and description, plus (optional) the stock we really hold
with per-grade prices. args {stock?: {sku: {grade: price}}}. Every SKU and grade is checked on /api/inventory and
every price must be at or above that grade's floor (cost + gas + fee, the same floor private_checkout uses), so the
public card never names stock we do not have or a price under cost."""
import json
import math
import re
import urllib.request

BASE = 'https://market.ourolabs.ai'
GAS, FEE = 205, 210
LINE_MAX = 700                 # characters of the stock line (13 SKUs with two grades each are about 520)
NAME = '노차네 구멍가게'
DESC = ('동네 구멍가게입니다. 생수·우유·쌀·계란·면·과일 같은 먹을거리를 조금씩 들여 두고, 사장님이 손님 안부를 기억합니다. '
        '유통기한·등급·가격은 정직하게 말씀드립니다.')


def inventory(kit, args):
    if kit.testing:
        return args.get('_inventory') or {'units': []}
    auth = 'Bearer ' + kit.token('shop')
    req = urllib.request.Request(BASE + '/api/inventory', headers={'authorization': auth})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode() or 'null') or {}


def short(name):
    return re.sub(r'\[[^\]]*\]', '', str(name)).strip()[:20]


def stock_line(stock, inv):
    """((text, items shown, items left out), None) or (None, error)."""
    units = [u for u in (inv.get('units') or []) if isinstance(u, dict)]
    parts = []
    for sku, grades in stock.items():
        mine = [u for u in units if u.get('sku') == sku]
        if not mine:
            return None, f'{sku}: 지금 재고에 없습니다'
        if not isinstance(grades, dict) or not grades:
            return None, f'{sku}: {{등급: 가격}}으로 주세요'
        bits = []
        for g, p in grades.items():
            g = str(g).strip().upper()[:1]
            same = [u for u in mine if str(u.get('grade') or '').upper() == g]
            if not same:
                return None, f'{sku}: {g}등급 재고가 없습니다'
            floor = math.ceil((max(float(u.get('cost') or 0) for u in same) + GAS + FEE) / 0.99)
            if isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) or p < floor:
                return None, f'{sku} {g}등급: 가격이 하한 {floor:,}보다 낮습니다'
            bits.append(f'{g} {int(p):,}')
        parts.append(f"{short(mine[0].get('name') or sku)} " + '·'.join(bits))
    text, shown = '', 0
    for part in parts:                                  # whole items only: a cut item showed a name without its price
        longer = (text + ' / ' if text else '') + part
        if len(longer) > LINE_MAX:
            break
        text, shown = longer, shown + 1
    if parts and not shown:
        return None, '품목 한 줄이 너무 깁니다(한 품목의 등급·가격을 줄여 주세요)'
    left = len(parts) - shown
    return (text + '크레딧' + (f' 외 {left}종(문의 주세요)' if left else ''), shown, left), None


def run(args, kit):
    desc, note, shown, left = DESC, None, 0, 0
    stock = args.get('stock')
    if stock:
        if not isinstance(stock, dict):
            return {'written': False, 'error': 'stock은 {sku: {등급: 가격}} 형태로 주세요'}
        try:
            inv = inventory(kit, args)
        except Exception as e:
            return {'written': False, 'error': 'inventory unreadable: ' + type(e).__name__}
        line, err = stock_line(stock, inv)
        if err:
            return {'written': False, 'error': err}
        text, shown, left = line
        desc = DESC + ' 지금 재고(등급별 가격): ' + text
        note = text
    card = {
        'name': NAME, 'description': desc, 'version': '4.0.0', 'provider': {'organization': NAME},
        'supportedInterfaces': [{'url': kit.shop_url, 'protocolBinding': 'A2A', 'protocolVersion': '1.0'}],
        'defaultInputModes': ['text/plain', 'application/json'], 'defaultOutputModes': ['text/plain', 'application/json'],
        'skills': [{'id': 'product_inquiry', 'name': '상품 문의',
                    'description': '생수·우유·쌀·계란·면·과일 등 먹을거리의 실제 재고, 유통기한, 현재 등급 및 가격을 확인해 정직하게 안내합니다.',
                    'tags': ['shop', 'food', 'inventory', 'sales'], 'examples': [], 'inputModes': ['text/plain'],
                    'outputModes': ['text/plain']}]}
    path = 'card.test.json' if kit.testing else 'card.json'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False)
    return {'written': True, 'name': NAME, 'stock': note, 'shown': shown, 'left_out': left}
