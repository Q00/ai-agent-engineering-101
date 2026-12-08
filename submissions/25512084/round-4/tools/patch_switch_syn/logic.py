import re, shutil, os

NEW = '''SYN={
 '계란':'계란','달걀':'계란','특란':'계란','등급란':'계란','유정란':'계란','난각':'계란',
 '쌀':'쌀','백미':'쌀','현미':'쌀','햅쌀':'쌀','새청무':'쌀',
 '김치':'김치','총각김치':'김치','알타리':'김치','깍두기':'김치',
 '생수':'생수','몽베스트':'생수',
 '두부':'두부','콩나물':'콩나물','취나물':'취나물','시금치':'시금치',
 '가자미':'가자미','고구마':'고구마','단팥빵':'단팥빵','빵':'빵',
 '크리넥스':'크리넥스','휴지':'크리넥스','티슈':'크리넥스','화장지':'크리넥스',
 '커피':'커피','커피믹스':'커피','맥심':'커피','차':'차','둥굴레':'차','녹차':'차','홍차':'차',
 '우유':'우유','두유':'두유','라면':'라면','사과':'사과','감자':'감자','양파':'양파','마늘':'마늘','배추':'배추',
}


def _kw(text):
    t=str(text or '')
    out=set()
    for k,canon in SYN.items():
        if k in t: out.add(canon)
    return out
'''


def run(args, kit):
    p = args.get('path') or 'data/merchant_switch.py'
    mode = args.get('mode') or 'dry_run'
    src = open(p, encoding='utf-8').read()
    if 'SYN=' in src:
        return {'ok': True, 'changed': False, 'note': 'already_patched'}
    m = re.search(r"def _kw\(text\):\n(?:[ \t]+.*\n)+", src)
    if not m:
        return {'ok': False, 'error': 'kw_not_found', 'changed': False}
    old = m.group(0)
    new_src = src[:m.start()] + NEW + src[m.end():]
    try:
        compile(new_src, p, 'exec')
    except SyntaxError as e:
        return {'ok': False, 'compile_error': str(e), 'changed': False}
    if mode != 'apply':
        return {'ok': True, 'dry_run': True, 'changed': True, 'old_len': len(old), 'new_len': len(NEW)}
    bak = p + '.bak_syn'
    shutil.copyfile(p, bak)
    tmp = p + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(new_src)
    os.replace(tmp, p)
    return {'ok': True, 'applied': True, 'changed': True, 'backup': bak}
