import re

def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

def run(args, kit):
    name = str(args.get('name', ''))
    grade = str(args.get('grade', '')).strip()
    hours = args.get('hours', '')
    price = args.get('price', '')
    rejected = False
    reason = ''
    reqv = _num(args.get('requested_volume_ml'))
    unitv = _num(args.get('unit_volume_ml'))
    reqc = _num(args.get('requested_count'))
    packc = _num(args.get('pack_count'))
    ru = str(args.get('requested_unit', '')).strip().lower()
    su = str(args.get('sale_unit', '')).strip().lower()
    if reqv is not None and unitv is not None and unitv > reqv * 1.5:
        rejected, reason = True, '요청 용량을 크게 초과하는 상품'
    if reqc is not None and packc is not None and packc > reqc:
        rejected, reason = True, '요청 개수를 초과하는 판매 묶음'
    if ru and su and ru != su:
        rejected, reason = True, '요청 낱개 조건과 판매 단위 불일치'
    if grade:
        first = f"시장 인증 {grade}등급 · 상품명 표기: {name}"
    else:
        first = f"상품명 표기: {name}"
    out = {'line': first, 'name': name, 'grade': grade, 'hours': hours, 'price': price}
    if rejected:
        out.update({'rejected': True, 'reason': reason})
    return out
