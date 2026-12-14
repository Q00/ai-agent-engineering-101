import json, time

def _grade_ok(o, a):
    g = str(o.get('claim') or o.get('grade') or '').upper()
    required = a.get('required_grade') or a.get('min_grade')
    excluded = a.get('excluded_grade') or a.get('exclude_grade')
    if required:
        order = {'A':3, 'B':2, 'C':1}
        if g not in order or order[g] < order.get(str(required).upper(), 0): return False
    if excluded:
        bad = {str(x).upper() for x in (excluded if isinstance(excluded, list) else [excluded])}
        if g in bad: return False
    return True

def _same_product(o, a):
    # Explicit identifiers are authoritative; never substitute a different SKU.
    wanted_sku = a.get('sku') or a.get('requested_sku')
    if wanted_sku and str(o.get('sku') or o.get('lot_sku') or '') != str(wanted_sku): return False
    wanted = a.get('requested_name') or a.get('product_name') or a.get('item_name')
    if wanted:
        name = str(o.get('name') or o.get('product_name') or '').strip().casefold()
        w = str(wanted).strip().casefold()
        if name != w and w not in name: return False
    category = a.get('category') or a.get('product_group') or a.get('item_group')
    if category:
        oc = str(o.get('category') or o.get('product_group') or o.get('group') or '').casefold()
        if oc and str(category).casefold() not in oc: return False
    qty = a.get('quantity') or a.get('requested_quantity') or a.get('qty')
    if qty is not None:
        available = o.get('available_qty', o.get('qty', o.get('quantity')))
        if available is not None:
            try:
                if int(available) < int(qty): return False
            except (ValueError, TypeError): return False
        unit = o.get('unit_quantity') or o.get('pack_qty')
        if unit is not None and a.get('unit_quantity') is not None and str(unit) != str(a['unit_quantity']): return False
    return True

def compose(c):
    a = c.get('args') or {}; options = list(c.get('options') or [])
    eligible = [o for o in options if _grade_ok(o, a) and _same_product(o, a)]
    rejected = len(options) - len(eligible); c['options'] = eligible
    if rejected and not eligible:
        return '확인한 재고가 고객님이 요청하신 상품·규격·등급 조건과 일치하지 않습니다. 조건에 맞는 재고가 없어 예약과 결제서를 만들지 않았습니다.'
    body = list(c.get('body') or []); missing = c.get('missing') or []
    if missing: body += [f'- {", ".join(missing)}: 지금 재고에 없습니다. 들여올 품목으로 적어 두었습니다.']
    if not eligible:
        top = [x for x in c.get('lines', []) if x.get('grade') in ('A','B')][:6]
        return '\n'.join(['지금 드릴 수 있는 것:'] + [f"- {x.get('name')} · 인증 등급 {x.get('grade')} · 남은 기한 약 {x.get('units',[{'hours':0}])[0].get('hours')}시간" for x in top] + ['원하시는 것을 말씀해 주시면 바로 결제서를 드립니다.'])
    o = eligible[0]
    reply = f"{o.get('name')} · 최종가 {o.get('price')}크레딧 · 인증 등급 {o.get('claim',o.get('grade',''))} · 남은 기한 약 {o.get('hours_left')}시간 · 예약 수량 1개\n결제서(checkout_jwt)는 이 답장의 데이터에 그대로 들어 있습니다. 옮겨 적지 말고 buy에 가게 이름 아마-ZONE만 넣으시면 결제됩니다.\n" + ('다시 찾아 주셔서 감사합니다. 단골 할인 '+str(c['rpct'])+'%를 넣었습니다.\n' if c.get('rpct') else '') + '\n'.join(body)
    reply += f"\n등급 {o.get('claim',o.get('grade',''))}은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증은 구매 후 {o.get('warranty_hours')}시간입니다.\n견적은 5분간 잡아 둡니다."
    if len(eligible)>1: reply += '\n결제서는 첫 상품을 먼저 드립니다. 결제하신 뒤 다음 상품 이름을 말씀해 주세요.'
    return reply

def run(args, kit): return {'ok':True,'tool':'replyform','has':['compose']}
