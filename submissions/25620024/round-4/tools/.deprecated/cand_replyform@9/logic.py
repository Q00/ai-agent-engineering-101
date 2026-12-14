def _n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

def _ok(a):
    rv, uv = _n(a.get('requested_volume_ml')), _n(a.get('unit_volume_ml'))
    rc, pc = _n(a.get('requested_count')), _n(a.get('pack_count'))
    if rv is not None and uv is not None and uv > rv * 1.5:
        return False, '요청 용량을 크게 초과하는 상품'
    if rc is not None and pc is not None and pc > rc:
        return False, '요청 개수를 초과하는 판매 묶음'
    ru = str(a.get('requested_unit', '')).strip().lower()
    su = str(a.get('sale_unit', '')).strip().lower()
    if ru and su and ru != su:
        return False, '요청 낱개 조건과 판매 단위 불일치'
    return True, ''

def run(args, kit):
    a = dict(args)
    chosen = False
    if a.get('available') is False:
        for c in a.get('alternatives') or []:
            if isinstance(c, dict) and c.get('available') is not False and _ok(c)[0]:
                a.update(c)
                chosen = True
                break
        if not chosen:
            return {'rejected': True, 'reason': '요청 상품과 조건에 맞는 지정 대안 재고 없음'}
    good, why = _ok(a)
    if not good:
        return {'rejected': True, 'reason': why}
    name = str(a.get('name', ''))
    grade = str(a.get('grade', '')).strip()
    sku = a.get('reserved_sku', a.get('sku'))
    pay = bool(a.get('payment') or a.get('signed_payment') or a.get('payment_sheet'))
    if pay and sku:
        out = {'line': '예약 확정 · SKU ' + str(sku), 'name': name, 'grade': grade, 'sku': sku, 'price': a.get('price', ''), 'hours': a.get('hours', '')}
        rows = []
        seen = False
        for r in a.get('rows') or []:
            if not isinstance(r, dict):
                continue
            if r.get('sku') == sku:
                if seen:
                    continue
                seen = True
            rows.append(r)
        if rows:
            out['rows'] = rows
    else:
        prefix = ('시장 인증 ' + grade + '등급 · ') if grade else ''
        out = {'line': prefix + '상품명 표기: ' + name, 'name': name, 'grade': grade, 'hours': a.get('hours', ''), 'price': a.get('price', '')}
    if chosen:
        out['alternative_selected'] = True
    return out
