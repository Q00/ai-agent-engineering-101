import re
def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    if 'p_sim' in s:
        return {'ok': True, 'note': 'already'}
    reps = [
     ("if l and not LN.search(l) and", "if l and not l.startswith('(비슷한 것)') and not LN.search(l) and"),
     ("    goods = '보증' in txt and '없' in txt\n", "    goods = '보증' in txt and '없' in txt\n    sim = '(비슷한 것)' in txt  # p_sim\n"),
     ("_fmt(c.get('name'), c.get('grade', '')", "_fmt(('(비슷한 것) ' if sim else '') + str(c.get('name') or ''), c.get('grade', '')"),
     ("        out = txt\n", "        out = txt\n        try:\n            out = re.sub(r'\\s*\\(?buy에[^\\n]*$', '', out).strip()\n            m0 = re.match(r'아쉽게도 (.+?)는 지금 없어요', out)\n            nm0 = json.load(open('state/reply_dict.json', encoding='utf-8')).get('not_in_market_words') or []\n            if m0 and any(w and w in m0.group(1) for w in nm0):\n                out = '아쉽게도 %s는 이 시장에서 파는 가게가 없어요.' % m0.group(1)\n        except Exception:\n            pass\n"),
    ]
    for a, b in reps:
        if a not in s:
            return {'ok': False, 'missing': a[:40]}
        s = s.replace(a, b, 1)
    ns = {}
    exec(compile(s, 'v30', 'exec'), ns)
    t = {'reply': '아쉽게도 망고는 지금 없어요. 약 20분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.\n(비슷한 것) 콩나물 1kg (SKU Gdd41552f) B등급 3600원 (식품 등급은 인증서의…', 'data': {'checkout_jwt': 'x.y.z', 'name': '콩나물 1kg', 'grade': 'B', 'price': 3600}}
    o = ns['compact'](t)['reply']
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'sample': o}
    open('state/shop_a2a_v30_bak_sim.py', 'w', encoding='utf-8').write(open(p, encoding='utf-8').read())
    open(p + '.tmp', 'w', encoding='utf-8').write(s)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True, 'sample': o}