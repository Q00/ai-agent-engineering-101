import httpx, json, os

def _stock(kit):
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(base + '/api/inventory', headers=headers, timeout=20)
    if r.status_code != 200:
        return None
    return r.json()

def run(args, kit):
    text = (args.get('text') or '').strip()
    who = args.get('claimed_from') or 'unknown'
    inv = _stock(kit)
    if inv is None:
        return {'reply': '지금은 재고 조회가 안 됩니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    units = inv.get('units', [])
    if '재고' in text or '있' in text or '뭐' in text:
        if not units:
            return {'reply': '지금 재고는 없습니다. 원하시는 물건을 말씀해 주시면 도매에서 구해 드릴 수 있는지 확인해 드리겠습니다.', 'state': 'input_required'}
        lines = ['%s %d개 (원가 %d, 등급 %s)' % (u.get('name'), 1, u.get('cost'), u.get('grade')) for u in units]
        return {'reply': '현재 재고:\n' + '\n'.join(lines) + '\n판매가는 원가 기준 최소 마진으로 안내드립니다.', 'state': 'input_required', 'data': {'units': units}}
    return {'reply': '재고 조회, 가격 문의, 특별 주문 중 무엇을 원하시는지 말씀해 주세요.', 'state': 'input_required'}
