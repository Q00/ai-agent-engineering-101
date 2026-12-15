import os
OLD = "    rep = APOL\n    data = None\n    try:\n        t = HASH.sub"
NEW = """    rep = APOL
    data = None
    try:
        for h in HASH.findall(str(args.get('text') or '')):
            for ln in open('state/refunds.jsonl', encoding='utf-8'):
                try:
                    j = json.loads(ln)
                except Exception:
                    continue
                if str(j.get('ref_tx', '')).lower() == h.lower():
                    return {'reply': '확인해 보니 이 결제는 이미 환불이 나갔습니다: %s 크레딧을 보내 드렸어요. 받으신 내역을 확인해 주세요.' % (int(j['wei']) // 10**15), 'state': 'completed'}
    except Exception:
        pass
    try:
        t = HASH.sub"""
def run(args, kit):
    p = 'state/shop_a2a_v40.py'
    src = open(p, encoding='utf-8').read()
    if 'ref_tx' in src:
        return {'ok': True, 'note': 'already patched'}
    if OLD not in src:
        return {'ok': False, 'err': 'anchor not found'}
    new = src.replace(OLD, NEW, 1)
    compile(new, 'v40', 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False}
    open('state/shop_a2a_v40_bak_rf.py', 'w', encoding='utf-8').write(src)
    open('state/shop_a2a_v40.tmp', 'w', encoding='utf-8').write(new)
    os.replace('state/shop_a2a_v40.tmp', p)
    return {'ok': True, 'applied': True}