import re, shutil

GATE = (
"    # GATE1: 상품 키워드 불일치 후보 거부\n"
"    if got and not sk:\n"
"        _qk=_kw(q)\n"
"        if _qk:\n"
"            _u0=got[1]\n"
"            _nm0=str(_u0.get('name') or cn.get(str(_u0.get('sku','')).lower(),{}).get('name') or '')\n"
"            _same=bool(mem and str(mem.get('sku') or '').lower()==str(_u0.get('sku','')).lower())\n"
"            if not (_qk & _kw(_nm0)) and not _same:\n"
"                got=None\n"
"    # GATE2: 규격 토큰 불일치 후보 거부\n"
"    if got:\n"
"        _sz=set(re.findall(r'(\\d+)\\s*(?:구|kg|롤|병|미|T|봉)',q))\n"
"        if _sz:\n"
"            _u0=got[1]\n"
"            _nm0=str(_u0.get('name') or cn.get(str(_u0.get('sku','')).lower(),{}).get('name') or '')\n"
"            _nsz=set(re.findall(r'(\\d+)\\s*(?:구|kg|롤|병|미|T|봉)',_nm0))\n"
"            if _nsz and not (_sz & _nsz):\n"
"                got=None\n"
)

ANCHOR = "    if not got:\n        brief=core.stock_brief(inv,cn,now)"
PATH = 'data/merchant_switch.py'
BAK = 'data/merchant_switch.py.bak_gate'


def patch(src):
    if 'GATE1: 상품 키워드' in src:
        return src, 'already'
    if ANCHOR not in src:
        return None, 'anchor not found'
    return src.replace(ANCHOR, GATE + ANCHOR, 1), None


def run(args, kit):
    args = args or {}
    mode = str(args.get('mode') or 'dry_run')
    src = args.get('_src')
    if src is None:
        try:
            src = open(PATH, encoding='utf-8').read()
        except OSError as e:
            return {'ok': False, 'error': 'read: ' + str(e)}
    new, err = patch(src)
    if err == 'already':
        return {'ok': True, 'already': True}
    if err:
        return {'ok': False, 'error': err}
    try:
        compile(new, PATH, 'exec')
    except SyntaxError as e:
        return {'ok': False, 'error': 'syntax: ' + str(e)}
    if mode != 'apply':
        return {'ok': True, 'dry_run': True, 'gate_chars': len(GATE), 'preview': new[:300]}
    if src == new:
        return {'ok': True, 'noop': True}
    try:
        shutil.copyfile(PATH, BAK)
        with open(PATH, 'w', encoding='utf-8') as f:
            f.write(new)
        chk = open(PATH, encoding='utf-8').read()
        compile(chk, PATH, 'exec')
        assert 'GATE1' in chk
    except Exception as e:
        try:
            shutil.copyfile(BAK, PATH)
        except Exception:
            pass
        return {'ok': False, 'error': 'write: ' + str(e), 'restored': True}
    return {'ok': True, 'applied': True, 'backup': BAK}
