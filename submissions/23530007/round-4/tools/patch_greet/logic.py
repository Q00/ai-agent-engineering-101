import re, os
FN = '''

def _greet(text):
    import re as _r
    t = str(text or '')
    for w in ['안녕하세요','안녕하십니까','안녕','감사합니다','감사해요','감사드립니다','고맙습니다','고마워요','고마워','알겠습니다','알겠어요','좋아요','좋습니다','수고하세요','수고','괜찮아요','반갑습니다','잘 부탁드립니다','부탁드립니다','그래요','오케이','네네','네','예','넵','아']:
        t = t.replace(w, ' ')
    t = _r.sub(r'[^가-힣A-Za-z0-9]', '', t)
    t = _r.sub(r'(요|니다|이요|하세요)+$', '', t)
    return len(t) < 2
'''
OLD = "        if rep.startswith('죄송합니다, 찾으시는') or rep.startswith('죄송해요, 찾으시는'):\n"
NEW = OLD + "            if _greet(text):\n                return {'reply': '안녕하세요! 찾으시는 물건을 말씀해 주시면 바로 알려 드릴게요.', 'state': 'input_required'}\n"
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if OLD not in s:
        return {'err': 'anchor missing'}
    if '_greet(' in s:
        return {'ok': 'already'}
    n = s.replace(OLD, NEW, 1) + FN
    compile(n, p, 'exec')
    ns = {}
    exec(FN, ns)
    chk = {x: ns['_greet'](x) for x in ['안녕하세요', '감사합니다', '네, 좋아요', '쌀 있나요?', '고등어 주세요', '고마워요!']}
    if not (chk['안녕하세요'] and chk['감사합니다'] and chk['고마워요!'] and not chk['쌀 있나요?'] and not chk['고등어 주세요']):
        return {'err': 'sample', 'chk': chk}
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_greet.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(p + '.tmp', p)
        return {'applied': True, 'chk': chk}
    return {'ok': True, 'chk': chk}