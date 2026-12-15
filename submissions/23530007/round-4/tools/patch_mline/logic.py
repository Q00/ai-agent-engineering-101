import re, os
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "def _mline(miss, mins):\n    return '·'.join(miss[:4]) + '는 지금 없습니다(다음 입고 약 %d분 뒤).' % mins\n"
    if old not in s:
        return {'ok': False, 'why': 'pattern not found'}
    new = '''def _mline(miss, mins):
    bad = {'집', '남은', '오늘', '지금', '내일', '이번'}
    try:
        d = json.load(open('state/reply_dict.json', encoding='utf-8'))
        bad |= set(str(x) for x in (d.get('not_product_words') or []))
    except Exception: pass
    try:
        d = json.load(open('state/aliases.json', encoding='utf-8'))
        m = d.get('modifiers') if isinstance(d, dict) else None
        bad |= set(str(x) for x in (m.keys() if isinstance(m, dict) else (m or [])))
    except Exception: pass
    ok = [w for w in miss if len(w) >= 2 and not re.search(r'\\d', w) and w not in bad and not re.search(r'(원|일|시간|개)$', w)]
    if not ok: return ''
    return '·'.join(ok[:4]) + '는 지금 없습니다(다음 입고 약 %d분 뒤).' % mins
'''
    n = s.replace(old, new)
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak413.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': bool(args.get('apply') and not kit.testing)}