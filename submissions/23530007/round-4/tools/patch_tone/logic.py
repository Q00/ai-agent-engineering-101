import os
def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    o = s
    R = [
     ("END = '사시려면 번호만 말씀하세요. buy에 yms979만 넣으세요'", "END = '마음에 드는 번호를 말씀해 주시면 바로 결제서 드릴게요. (buy에 yms979만 넣어 주세요)'"),
     ("END2 = '사시려면 번호만 말씀하세요'", "END2 = '마음에 드는 번호를 말씀해 주세요. (buy에 yms979만 넣어 주세요)'"),
     ("'%s는 지금 없습니다(다음 입고 약 20분 뒤).' % '·'.join(ws[:4])", "'아쉽게도 %s는 지금 없어요. 약 20분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % '·'.join(ws[:4])"),
     ("if len(out) > 200:\n            out = out[:199]", "if len(out) > 250:\n            out = out[:249]"),
     ("r['reply'] = out[:200]\n        return r", "r['reply'] = out[:250]\n        return r"),
     ("if len(o) <= 200:", "if len(o) <= 250:"),
     ("[:200 - 18]", "[:250 - 40]"),
     ("    r['reply'] = out[:200]\n    return r", "    r['reply'] = out[:250]\n    return r"),
     ("    ml = _miss(txt, head)\n", "    ml = _miss(txt, head)\n    if '지난번' not in txt and (rows or cs):\n        head = ['안녕하세요, 찾아 주셔서 감사해요!'] + head\n"),
    ]
    miss = []
    for a, b in R:
        if a in s:
            s = s.replace(a, b, 1)
        else:
            miss.append(a[:30])
    ns = {}
    compile(s, p, 'exec')
    exec(s, ns)
    t = {'reply': '1번 계란 (SKU Gab7c8b3d) B등급 기한 3일 5,000원', 'data': {'checkout_jwt': 'x'}}
    out = ns['compact'](t)['reply']
    ok = len(out) <= 250 and '안녕하세요' in out and '결제서' in out
    if args.get('apply') and ok and not kit.testing:
        open('state/shop_a2a_v30_bak_tone.py', 'w', encoding='utf-8').write(o)
        open(p + '.tmp', 'w', encoding='utf-8').write(s)
        os.replace(p + '.tmp', p)
    return {'ok': ok, 'missed': miss, 'sample': out}