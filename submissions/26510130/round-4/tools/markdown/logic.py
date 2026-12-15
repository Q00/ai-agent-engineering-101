def run(args, kit):
    t=float(args.get('target_price',0))
    h=float(args.get('hours_left',0))
    perishable=args.get('perishable',True)
    c=args.get('clearance_price')
    if not perishable or h>=72:
        price=round(t)
        band='normal'
    elif h>=48:
        price=round(t*0.95)
        band='72-48h'
    elif h>=24:
        price=round(t*0.85)
        band='48-24h'
    else:
        if c is None:
            price=round(t*0.4) if h<12 else round(t*0.85)
            band='under-12h' if h<12 else 'under-24h-clearance-needed'
        else:
            price=round(float(c)*0.4) if h<12 else round(float(c))
            band='under-12h-clearance' if h<12 else 'clearance'
    return {'ok':True,'price':price,'band':band,'hours_left':h}
