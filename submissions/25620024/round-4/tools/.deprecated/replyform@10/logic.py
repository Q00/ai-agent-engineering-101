def _match(o,r):
    w=str(r.get('requested_name') or r.get('product_name') or r.get('name') or '').casefold()
    n=str(o.get('name') or o.get('product_name') or '').casefold()
    if w and w not in n and n not in w:return False
    sku=r.get('sku') or r.get('requested_sku')
    return not sku or str(sku)==str(o.get('sku') or o.get('lot_sku') or '')
def _line(o):
    n=o.get('name') or o.get('product_name') or '상품'
    u=o.get('unit') or o.get('unit_name') or '판매 단위'
    g=o.get('claim') or o.get('grade') or '확인 불가'
    h=o.get('hours',o.get('remaining_hours'))
    p=o.get('price',o.get('final_price'))
    hs=('남은 소비기한 약 '+str(h)+'시간') if h is not None else '남은 소비기한 확인 불가'
    ps=(format(p,',')+'크레딧') if isinstance(p,(int,float)) else (str(p) if p is not None else '최종가 확인 불가')
    return '- '+str(n)+' · '+str(u)+' · '+str(g)+'등급 · '+hs+' · '+ps
def run(args,kit):
    c=args or {}; opts=list(c.get('options') or [])
    req=c.get('requests') or c.get('items') or c.get('requested_items')
    if req:
        body=[]; chosen=[]
        for r in req:
            r=r if isinstance(r,dict) else {'name':str(r)}
            hit=next((o for o in opts if _match(o,r)),None)
            if hit:
                chosen.append(hit); body.append(_line(hit))
            else:
                body.append('- '+str(r.get('requested_name') or r.get('product_name') or r.get('name') or '요청 상품')+': 품절')
        c['options']=chosen; c['body']=body+list(c.get('body') or [])
    else:
        a=c.get('args') or {}; chosen=[o for o in opts if _match(o,a)]
        c['options']=chosen
        if not chosen:return '확인한 재고가 요청 상품·규격과 일치하지 않아 예약과 결제서를 만들지 않았습니다.'
    text='\n'.join(str(x) for x in c.get('body') or [])
    pay=c.get('payment') or c.get('checkout') or c.get('signed_payment')
    if pay:text+='\n'+str(pay)
    return {'text':text,'options':c.get('options',[]),'body':c.get('body',[])}
