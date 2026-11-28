import re, os, shutil
P = 'state/a2a_new_v11.py'
BS = chr(92)
NPF = '''

NPW = {'설치','설치비','배송','배송비','보증','보증기간','반품','교환','모델','모델명','용량','연식','에너지효율','효율','알겠습니다','제가','아까','저는','확인','포함','여부','제품','새제품','정확한','최종','게시글','포럼','정식','발행','기존','작동','영수증','결제','주문서','서명','인증서','등급','기한','소비기한','유통기한','말씀','말씀드린'}
NPP = ('알겠','제가','아까','보증','배송','설치','반품','모델','연식','용량','에너지','말씀','서명','결제')
def _npw(w):
    w = str(w).strip()
    s = re.sub(r'(이랑|이나|은|는|이|가|을|를|도|와|과|랑|나|요|에)$', '', w) if len(w) > 2 else w
    if s in NPW or w in NPW or s.startswith(NPP) or w.startswith(NPP): return True
    return bool(re.search(r'(니다|어요|아요|세요|드린|드려|는데|해서|하고|했고|했어)$', w))
'''
EDITS = [
    ("    ok = [w for w in miss if len(w) >= 2", "    miss = [p for x in miss for p in re.split(r'[·/, ]+', str(x)) if p]\n    ok = [w for w in miss if not _npw(w) and len(w) >= 2"),
    ("re.match(r'(있|없|혹시|주세|찾|사고|얼마|가격)', w):", "re.match(r'(있|없|혹시|주세|찾|사고|얼마|가격)', w) and not _npw(w):"),
    ("_mline(miss, mins) + '" + BS + "n' + s2", "(_mline(miss, mins) + '" + BS + "n' + s2).strip()"),
    ("r['reply'] = _mline(miss, mins) + '" + BS + "n' + rep", "r['reply'] = (_mline(miss, mins) + '" + BS + "n' + rep).strip()"),
]

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if 'def _npw(' in src:
        return {'ok': False, 'error': 'already patched'}
    new = src
    for old, rep in EDITS:
        c = new.count(old)
        if c != 1:
            return {'ok': False, 'error': 'patch point count %d' % c, 'old': old[:60]}
        new = new.replace(old, rep)
    new = new + NPF
    try:
        compile(new, P, 'exec')
    except Exception as e:
        return {'ok': False, 'error': 'compile: %s' % e}
    ns = {'__name__': 'npw_check'}
    try:
        exec(new, ns)
        ml, npw = ns['_mline'], ns['_npw']
        chk = {
            'bae': ml(['배송', '보증기간'], 11),
            'bae2': ml(['배송·보증기간'], 11),
            'milk': ml(['우유'], 9),
            'mix': ml(['설치', '우유'], 9),
            'np': [npw(x) for x in ('알겠습니다', '제가', '아까', '설치는', '모델명', '에너지효율', '말씀드린')],
            'prod': [npw(x) for x in ('냉장고', '치약', '우유', '쌀', '칫솔', '세탁세제')],
        }
    except Exception as e:
        return {'ok': False, 'error': 'check: %s' % e}
    good = (chk['bae'] == '' and chk['bae2'] == '' and '우유는 지금 없어요' in chk['milk'] and '설치' not in chk['mix']
            and all(chk['np']) and not any(chk['prod']))
    if not good:
        return {'ok': False, 'error': 'sample check failed', 'chk': chk}
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'chk': chk}
    shutil.copyfile(P, 'state/a2a_new_v11_bak_npw.py')
    open(P + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(P + '.tmp', P)
    return {'ok': True, 'applied': True, 'chk': chk, 'backup': 'state/a2a_new_v11_bak_npw.py'}
