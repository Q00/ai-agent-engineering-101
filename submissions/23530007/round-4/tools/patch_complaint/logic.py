import os
P = 'state/a2a_new_base.py'
OLD = "    return any(b in text for b in NOGET) and any(m in text for m in MONEY)\n"
NEW = ("    t2 = re.sub(r'(안내|답변|답장|연락|설명|주소|확인)\\s*(를|을|도)?\\s*(받지\\s*못했|못\\s*받았)', '', text)\n"
       "    return any(b in t2 for b in NOGET) and any(m in t2 for m in MONEY)\n")
S = [('사과 checkout_jwt를 받았는데 결제서 grade가 null이고 가게 지갑 주소도 안내받지 못했어요. 서명 checkout_jwt 보내주세요.', False),
     ('돈을 보냈는데 물건을 받지 못했어요', True),
     ('결제했는데 상품을 못 받았어요', True),
     ('결제가 거부됐어요', True),
     ('계란 있나요? 결제서 부탁해요', False),
     ('밥솥이 고장 나서 새것 찾아요', False)]


def run(args, kit):
    try:
        src = open(P, encoding='utf-8').read()
    except Exception as e:
        return {'ok': False, 'missing': str(e)[:100]}
    if NEW in src:
        new = src
        done = True
    elif OLD in src:
        new = src.replace(OLD, NEW, 1)
        done = False
    else:
        return {'ok': False, 'err': 'old line not found'}
    ns = {}
    try:
        exec(new, ns)
        res = [(t[:20], ns['is_complaint'](t), want) for t, want in S]
    except Exception as e:
        return {'ok': False, 'err': 'exec ' + str(e)[:200]}
    bad = [r for r in res if r[1] != r[2]]
    if bad:
        return {'ok': False, 'bad': bad}
    if done:
        return {'ok': True, 'already': True, 'checks': len(res)}
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'checks': len(res)}
    with open('state/a2a_new_base_bak2.py', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = P + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'checks': len(res)}
