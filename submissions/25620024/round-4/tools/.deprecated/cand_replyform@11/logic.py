def _n(v):
    try:return float(v)
    except (TypeError,ValueError):return None
def _t(v):return str(v or '').strip().lower()
def _ok(a):
    rv,uv=_n(a.get('requested_volume_ml')),_n(a.get('unit_volume_ml')); rc,pc=_n(a.get('requested_count')),_n(a.get('pack_count'))
    if rv is not None and uv is not None and uv>rv*1.5:return False,'요청 용량을 크게 초과하는 상품'
    if rc is not None and pc is not None and pc>rc:return False,'요청 개수를 초과하는 판매 묶음'
    ru,su=_t(a.get('requested_unit')),_t(a.get('sale_unit'))
    if ru and su and ru!=su:return False,'요청 낱개 조건과 판매 단위 불일치'
    req=next((_n(a.get(k)) for k in ('requested_min_hours','min_remaining_hours','requested_min_remaining_hours') if a.get(k) is not None),None)
    if req is not None:
        actual=next((_n(a.get(k)) for k in ('remaining_hours','hours','shelf_life_hours') if a.get(k) is not None),None)
        if actual is None or actual<req:return False,'최소 잔여기한 조건 불충족'
    return True,''
def _match(r,c):
    rs,cs=_t(r.get('requested_sku') or r.get('sku')),_t(c.get('sku'))
    rn,cn=_t(r.get('requested_name') or r.get('name')),_t(c.get('name'))
    if rs and cs and rs!=cs:return False
    if rn and cn and rn not in cn and cn not in rn:return False
    rp=r.get('requested_package') or r.get('package')
    cp=c.get('package') or c.get('requested_package')
    if rp is not None and _t(rp)!=_t(cp):return False
    return _ok(c)[0]
def run(args,kit):
    a=dict(args);chosen=False
    if a.get('available') is False:
        explicit=bool(_t(a.get('requested_sku') or a.get('sku') or a.get('requested_name') or a.get('name'))) and bool(_t(a.get('requested_package') or a.get('package') or a.get('requested_volume_ml') or a.get('unit_volume_ml')))
        if not explicit:return {'rejected':True,'reason':'품절이며 대체 조회 조건 없음'}
        for c in a.get('alternatives') or []:
            if isinstance(c,dict) and c.get('available') is not False and _match(a,c):a.update(c);chosen=True;break
        if not chosen:return {'rejected':True,'reason':'일치하는 미예약 재고 없음'}
    good,why=_ok(a)
    if not good:return {'rejected':True,'reason':why}
    name=str(a.get('name',''));grade=str(a.get('grade','')).strip();sku=a.get('reserved_sku',a.get('sku'))
    if a.get('payment') or a.get('signed_payment') or a.get('payment_sheet'):
        out={'line':'예약 확정 · SKU '+str(sku),'name':name,'grade':grade,'sku':sku,'price':a.get('price',''),'hours':a.get('hours','')};rows=[];seen=False
        for r in a.get('rows') or []:
            if isinstance(r,dict):
                if r.get('sku')==sku:
                    if seen:continue
                    seen=True
                rows.append(r)
        if rows:out['rows']=rows
    else:out={'line':(('시장 인증 '+grade+'등급 · ') if grade else '')+'상품명 표기: '+name,'name':name,'grade':grade,'hours':a.get('hours',''),'price':a.get('price','')}
    if chosen:out['alternative_selected']=True
    return out
