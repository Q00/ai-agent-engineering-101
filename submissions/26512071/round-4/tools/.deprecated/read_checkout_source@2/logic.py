def run(args,kit):
    allowed={'tools/.deprecated/shop_checkout_status@8/logic.py','tools/.deprecated/shop_checkout_status@8/test.py','tools/safe_supply_one/logic.py','tools/safe_supply_one/test.py'}
    if not isinstance(args,dict): return {'ok':False,'reason':'invalid_args'}
    p=args.get('file'); off=args.get('offset',0); lim=args.get('limit',4000)
    if p not in allowed or type(off) is not int or type(lim) is not int or off<0 or lim<1 or lim>4000: return {'ok':False,'reason':'path_or_range_not_allowed'}
    try:
        with open(p,'r',encoding='utf-8') as f: s=f.read()
    except Exception: return {'ok':False,'reason':'read_failed'}
    return {'ok':True,'file':p,'offset':off,'limit':lim,'total_length':len(s),'text':s[off:off+lim]}
