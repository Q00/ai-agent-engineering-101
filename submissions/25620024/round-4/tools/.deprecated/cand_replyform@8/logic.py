def _num(v):
    try: return float(v)
    except (TypeError,ValueError): return None

def _valid(a):
    rv=_num(a.get('requested_volume_ml')); uv=_num(a.get('unit_volume_ml'))
    rc=_num(a.get('requested_count')); pc=_num(a.get('pack_count'))
    ru=str(a.get('requested_unit','')).strip().lower(); su=str(a.get('sale_unit','')).strip().lower()
    if rv is not None and uv is not None and uv > rv*1.5: return False,'요청 용량을 크게 초과하는 상품'
    if rc is not None and pc is not None and pc > rc: return False,'요청 개수를 초과하는 판매 묶음'
    if ru and su and ru != su: return False,'요청 낱개 조건과 판매 단위 불일치'
    return True,''

def run(args, kit):
    a=dict(args); chosen=False
    if a.get('available') is False:
        for c in a.get('alternatives') or []:
            if isinstance(c,dict) and c.get('available') is not False and _valid(c)[0]:
                a.update(c); chosen=True; break
        if not chosen: return {'rejected':True,'reason':'요청 상품과 조건에 맞는 지정 대안 재고 없음'}
    ok,why=_valid(a); grade=str(a.get('grade','')).strip(); name=str(a.get('name',''))
    out={'line':(('시장 인증 '+grade+'등급 · ') if grade else '')+'상품명 표기: '+name,'name':name,'grade':grade,'hours':a.get('hours',''),'price':a.get('price','')}
    if not ok: out.update({'rejected':True,'reason':why})
    if chosen: out['alternative_selected']=True
    return out
