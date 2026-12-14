import json, time

def _grade_ok(o, a):
    g = str(o.get('claim') or o.get('grade') or '').upper()
    required = a.get('required_grade') or a.get('min_grade')
    excluded = a.get('excluded_grade') or a.get('exclude_grade')
    if required:
        req = str(required).upper()
        order = {'A':3, 'B':2, 'C':1}
        if g not in order or order[g] < order.get(req, 0): return False
    if excluded:
        bad = {str(x).upper() for x in (excluded if isinstance(excluded, list) else [excluded])}
        if g in bad: return False
    return True

def compose(c):
    a = c.get('args') or {}; options = list(c.get('options') or [])
    eligible = [o for o in options if _grade_ok(o, a)]
    rejected = len(options) - len(eligible)
    c['options'] = eligible
    body = list(c.get('body') or [])
    if rejected and not eligible:
        req = a.get('required_grade') or a.get('min_grade')
        exc = a.get('excluded_grade') or a.get('exclude_grade')
        cond = ('필수 등급 ' + str(req) if req else '') + ((' 제외 등급 ' + str(exc)) if exc else '')
        return '확인한 상품의 인증 등급이 고객님 조건(' + (cond or '지정 조건') + ')을 충족하지 않습니다. 조건에 맞는 재고가 없어 예약과 결제서를 만들지 않았습니다.'
    missing = c.get('missing') or []
    if missing:
        body += [f'- {", ".join(missing)}: 지금 재고에 없습니다. 들여올 품목으로 적어 두었습니다.']
    if not eligible:
        top = [x for x in c.get('lines', []) if x.get('grade') in ('A','B')][:6]
        body = ['지금 드릴 수 있는 것:'] + [f"- {x.get('name')} · 인증 등급 {x.get('grade')} · 남은 기한 약 {x.get('units',[{'hours':0}])[0].get('hours')}시간" for x in top] + ['원하시는 것을 말씀해 주시면 바로 결제서를 드립니다.']
        return '\n'.join(body)
    o = eligible[0]
    first = f"{o.get('name')} · 최종가 {o.get('price')}크레딧 · 인증 등급 {o.get('claim', o.get('grade',''))} · 남은 기한 약 {o.get('hours_left')}시간 · 예약 수량 1개"
    payment = '결제서(checkout_jwt)는 이 답장의 데이터에 그대로 들어 있습니다. 옮겨 적지 말고 buy에 가게 이름 아마-ZONE만 넣으시면 결제됩니다.'
    head = ''
    if c.get('rpct') and eligible: head = f"다시 찾아 주셔서 감사합니다. 단골 할인 {c['rpct']}%를 넣었습니다.\n"
    if c.get('clines'): head = '\n'.join(c['clines']) + '\n' + head
    advice = str((c.get('d') or {}).get('advice') or '').strip()
    reply = first + '\n' + payment + '\n' + head + '\n'.join(body) + (('\n' + advice) if advice else '')
    if len(eligible) > 1: reply += '\n결제서는 첫 상품을 먼저 드립니다. 결제하신 뒤 다음 상품 이름을 말씀해 주세요.'
    reply += f"\n등급 {o.get('claim', o.get('grade',''))}은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증은 구매 후 {o.get('warranty_hours')}시간입니다.\n견적은 5분간 잡아 둡니다."
    return reply

def run(args, kit):
    return {'ok': True, 'tool': 'replyform', 'has': ['compose']}
