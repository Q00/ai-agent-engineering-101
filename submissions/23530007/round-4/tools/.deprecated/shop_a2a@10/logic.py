import re
NS = {}
NEWB = re.compile(r'고장|환불|불량|망가|깨졌|상했|부서졌|결제가\s*(거절|실패|안\s*됐|안\s*돼)|돈을\s*보냈')
def _load():
    if not NS:
        src = open('state/shop_a2a_v9.py', encoding='utf-8').read()
        NS['__name__'] = 'shop_a2a_v9'
        exec(compile(src, 'shop_a2a_v9', 'exec'), NS)
        NS['BREAK'] = NEWB
def run(args, kit):
    try:
        _load()
        if args.get('_selftest'):
            t = args['_selftest']
            return {'defer': bool(NS['BREAK'].search(t))}
        return NS['run'](args, kit)
    except Exception:
        return {'reply': '잠시 확인이 늦어요. 한 번 더 말씀해 주세요.', 'state': 'input_required'}