import os, shutil, json
P = 'state/shop_a2a_v30.py'
ADD = '''

GA_NOTE = '[가전 안내] 결제서에 적힌 금액이 전부이고, 배송·설치비 같은 추가 비용은 없습니다. 보증: 결제 후 72시간 안에 시장에 고장 기록이 올라오면 1회 환불해 드립니다. 단순 변심 반품은 받지 않습니다. 등급(A/B)은 위에 적힌 그대로입니다. 설치는 상품명에 적힌 대로입니다(냉장고: 삼성 무료설치 상품, TV: 기사방문설치).'
GA_W = ('냉장고', '건조기', '티비', '청소기', '밥솥', '전자레인지', '매트리스')
def _ga_skus():
    try:
        w = json.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku')
        return [str(k) for k in (w.keys() if isinstance(w, dict) else (w or []))]
    except Exception:
        return []
def _ga_hit(text, data, skus):
    t = str(text or '')
    if any(w in t for w in GA_W) or 'tv' in t.lower():
        return True
    ds = json.dumps(data, ensure_ascii=False) if data else ''
    return any(s and (s in t or s in ds) for s in skus)
_RUN_PRE_GA = run
def run(args, kit):
    r = _RUN_PRE_GA(args, kit)
    try:
        if isinstance(r, dict) and not r.get('defer') and r.get('reply') and '[가전 안내]' not in str(r['reply']):
            a = args if isinstance(args, dict) else {}
            if _ga_hit(a.get('text'), r.get('data'), _ga_skus()):
                r = dict(r, reply=str(r['reply']).rstrip() + chr(10) + GA_NOTE)
    except Exception:
        pass
    return r
'''

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if '_RUN_PRE_GA' in src:
        return {'ok': False, 'error': 'already patched'}
    new = src + ADD
    try:
        compile(new, P, 'exec')
    except Exception as e:
        return {'ok': False, 'error': 'compile: %s' % e}
    ns = {'run': lambda a, k: {'reply': 'x', 'state': 'completed'}, 'json': json}
    try:
        exec(ADD, ns)
        h = ns['_ga_hit']
        chk = {'fridge': h('냉장고 설치비 포함인가요?', None, []), 'egg': h('계란 있어요?', {'sku': 'G00000001'}, ['G4e4eabdb']),
               'skud': h('이걸로 주세요', {'sku': 'G4e4eabdb'}, ['G4e4eabdb']), 'tv': h('TV 있나요', None, []),
               'out': ns['run']({'text': '냉장고 있어요?'}, None)['reply'], 'out_egg': ns['run']({'text': '계란 있어요?'}, None)['reply']}
    except Exception as e:
        return {'ok': False, 'error': 'check: %s' % e}
    good = chk['fridge'] and not chk['egg'] and chk['skud'] and chk['tv'] and chk['out'].count('[가전 안내]') == 1 and chk['out_egg'] == 'x'
    if not good:
        return {'ok': False, 'error': 'sample check failed', 'chk': chk}
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'chk': {k: v for k, v in chk.items() if k != 'out'}}
    shutil.copyfile(P, 'state/shop_a2a_v30_bak_ga.py')
    open(P + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(P + '.tmp', P)
    return {'ok': True, 'applied': True, 'backup': 'state/shop_a2a_v30_bak_ga.py'}
