import os
ALLOWED={'evaluation/sales-readiness/existing-offer-20261125T094841/requirements.md','evaluation/sales-readiness/existing-offer-20261125T094841/rules-decision.md','tools/shop_checkout_status/logic.py','tools/shop_checkout_status/permission.yml','tools/publish_shop_card/logic.py','tools/publish_shop_card/permission.yml','evaluation/sales-readiness/final-concurrency-20261125T010847/checkout-source.py'}
def run(args,kit):
    if not isinstance(args,dict) or not isinstance(args.get('file'),str): return {'ok':False,'error':'file_required'}
    name=args['file']
    if name not in ALLOWED or any(x in name.lower() for x in ('key','jwt','secret','token')): return {'ok':False,'error':'file_not_allowed'}
    offset=args.get('offset',0); limit=args.get('limit',6000)
    if not isinstance(offset,int) or not isinstance(limit,int) or offset<0 or limit<0 or limit>6000: return {'ok':False,'error':'invalid_range'}
    base=os.path.abspath(os.getcwd()); path=os.path.abspath(os.path.join(base,name))
    if not path.startswith(base+os.sep): return {'ok':False,'error':'path_escape'}
    try:
        with open(path,'r',encoding='utf-8') as f: text=f.read()
    except Exception as e: return {'ok':False,'error':'read_failed','detail':type(e).__name__}
    return {'ok':True,'file':name,'offset':offset,'limit':limit,'text':text[offset:offset+limit]}
