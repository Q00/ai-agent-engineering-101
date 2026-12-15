import os

P = 'state/a2a_new_base.py'
OLD = "def is_complaint(text):\n    if any(b in text for b in BAD):\n        return True\n"
NEW = r'''import re as _re
REPL = _re.compile(r'(고장\s*(이\s*)?(나서|났는데|났어서)|망가져서|깨져서|부서져서)[\s\S]{0,80}(알아보|찾|사려|살\s*수|있나요|있을까요|있으신가요|필요|바꾸|교체|새로|구매하)')
OURS = _re.compile(r'(여기서|여기\s*산|이\s*가게|yms979|저번|지난번|에서\s*(산|샀|구매|구입|주문)|샀는데|샀던|구입한|주문한|받은\s*(물건|거|게)|받았는데)')
HARD = ('환불', '불량', '상했', '결제가 거부', '결제 거부', '돈만 나가')
def is_complaint(text):
    if any(b in text for b in BAD):
        if REPL.search(text) and not OURS.search(text) and not any(h in text for h in HARD):
            return False
        return True
'''
CASES = [
    ('안녕하세요. 집에서 쓰던 밥솥이 고장 나서 에너저틱 보온전기밥솥 9~10인용 UEC-180을 알아보고 있습니다. 결제서 부탁합니다.', False),
    ('전자레인지가 고장 나서 새로 사려고요. 있나요?', False),
    ('여기서 산 밥솥이 고장 났어요', True),
    ('지난번에 산 계란이 상했어요', True),
    ('환불해 주세요', True),
    ('저번에 산 선풍기가 고장 나서 교체하고 싶어요', True),
]


def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if 'REPL = _re.compile' in src:
        return {'ok': True, 'status': 'already'}
    if OLD not in src:
        return {'ok': False, 'status': 'old function not found'}
    new = src.replace(OLD, NEW, 1)
    compile(new, P, 'exec')
    ns = {}
    exec(new, ns)
    res = [(t[:20], ns['is_complaint'](t), want) for t, want in CASES]
    ok = all(r[1] == r[2] for r in res)
    out = {'ok': ok, 'checks': res, 'written': False}
    if ok and args.get('apply') and not getattr(kit, 'testing', False):
        with open('state/a2a_new_base_bak1.py', 'w', encoding='utf-8') as f:
            f.write(src)
        tmp = P + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(new)
        os.replace(tmp, P)
        out['written'] = True
    return out
