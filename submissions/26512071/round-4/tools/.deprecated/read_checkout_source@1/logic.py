import os
ALLOWED={'tools/.deprecated/shop_checkout_status@9/logic.py','tools/.deprecated/shop_checkout_status@9/test.py','adoption_claim.json'}
def run(args,kit):
    if not isinstance(args,dict): return {'ok':False,'reason':'invalid_args'}
    p=args.get('file'); off=args.get('offset',0); lim=args.get('limit',6000)
    if p not in ALLOWED or not isinstance(off,int) or not isinstance(lim,int) or off<0 or lim<1 or lim>6000: return {'ok':False,'reason':'path_or_range_not_allowed'}
    try:
        with open(p,'r',encoding='utf-8') as f: s=f.read()
        return {'ok':True,'file':p,'offset':off,'text':s[off:off+lim]}
    except Exception as e: return {'ok':False,'reason':'read_failed'}
