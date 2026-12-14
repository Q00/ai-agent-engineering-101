def run(args, kit):
    options=args.get('options') or []
    sku=str(args.get('sku') or args.get('requested_sku') or '')
    wanted=str(args.get('requested_name') or args.get('product_name') or '')
    qty=args.get('quantity',args.get('requested_quantity',args.get('qty',1)))
    try: qty=int(qty)
    except: qty=1
    def ok(o):
        os=str(o.get('sku') or o.get('lot_sku') or '')
        if sku and os!=sku:return False
        if wanted:
            n=str(o.get('name') or o.get('product_name') or '')
            if wanted.casefold() not in n.casefold():return False
        return True
    chosen=[o for o in options if ok(o)]
    if not chosen:
        return {'state':'completed','eligible':False,'reply':'확인한 재고가 고객님이 요청하신 상품·규격과 일치하지 않습니다. 조건에 맞는 재고가 없어 예약과 결제서를 만들지 않았습니다.'}
    o=chosen[0]; name=str(o.get('name') or o.get('product_name') or '상품')
    unit=o.get('unit_weight',o.get('weight',o.get('판매단위중량')))
    pack=o.get('pack_qty',o.get('pack_size',o.get('입수')))
    details=[]
    if unit is not None: details.append(str(unit))
    if pack is not None: details.append('입수 '+str(pack))
    if not details: details=['포장량 확인 불가']
    line=f"{name} ({'·'.join(details)})"
    return {'state':'completed','eligible':True,'sku':o.get('sku'),'line':line,'reserved_quantity':qty,'reply':line+f"\n예약 수량: {qty}개"}
