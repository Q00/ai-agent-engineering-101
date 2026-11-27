import re

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    lines = src.split('\n')
    idx = [i for i, l in enumerate(lines) if l.startswith('NOC = re.compile(')]
    if not idx:
        return {'ok': False, 'err': 'NOC line not found'}
    i = idx[0]
    if 'p_noc' in lines[i]:
        return {'ok': True, 'note': 'already patched'}
    new = "NOC = re.compile(r'C\\s*등급\\S*\\s*(은|는)?\\s*(안|말고|빼|싫|제외)|A\\s*[·,/와]?\\s*B\\s*(등급)?\\s*만|C\\s*(는|은)?\\s*(안|말고|빼)|C\\s*(라|라서|이라|여서)?\\s*안\\s*(살|사)|A\\s*(나|이나|랑|와|,|/|·)\\s*B|B\\s*등급\\s*이상')  # p_noc"
    lines[i] = new
    out = '\n'.join(lines)
    try:
        compile(out, p, 'exec')
    except Exception as e:
        return {'ok': False, 'err': str(e)}
    ns = {}
    m = re.compile(re.search(r"re\.compile\(r'(.*)'\)", new).group(1))
    tests = ['고구마스틱은 C라 안 살게요. A나 B 있으면', 'A·B만 주세요', 'B등급 이상으로', '둥굴레차 있나요']
    res = [bool(m.search(t)) for t in tests]
    if res != [True, True, True, False]:
        return {'ok': False, 'err': 'regex test', 'res': res}
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'dry': True, 'res': res}
    open('state/a2a_new_v11_bak_noc.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(out)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True, 'res': res}
