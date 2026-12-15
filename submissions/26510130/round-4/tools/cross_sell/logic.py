def run(args, kit):
    sku=str(args.get('sku') or '')
    held=args.get('held') or []
    pairs={'G08f8a849':'G02f9f99','G02f9f99':'G08f8a849','G31c40343':'G08f8a849','Gab7c8b3d':'G5c96ee78','G5c96ee78':'Gab7c8b3d','G5e1cf31':'G010b96aa','G010b96aa':'G5e1cf31','G180066f2':'G02f9f99','G00c60e91':'Ge7c7a1f6','G0746760c':'Ge7c7a1f6'}
    candidate=pairs.get(sku)
    available=[]
    for x in held:
        if isinstance(x,str): available.append(x)
        elif isinstance(x,dict) and x.get('sku'): available.append(str(x['sku']))
    if candidate and (not held or candidate in available):
        return {'ok':True,'complement_sku':candidate,'discount_percent':3,'message':'함께 구매 시 보완상품 3% 할인'}
    return {'ok':True,'complement_sku':None,'discount_percent':0}
