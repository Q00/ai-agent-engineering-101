import re, os
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "        if noc_on:\n            units = [u for u in units if str(u.get('grade')).upper() != 'C']; sc = []"
    new = "        if noc_on or not re.search(r'마감|떨이|처분|싸게|싼\\s*것|싼\\s*거|제일\\s*싼|저렴한|C\\s*등급?\\S*\\s*(도|라도)\\s*(괜찮|좋|상관|돼)', text):\n            units = [u for u in units if str(u.get('grade')).upper() != 'C']; sc = []"
    if old not in s:
        return {'ok': False, 'why': 'old missing or already patched'}
    s2 = s.replace(old, new)
    compile(s2, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_conly.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(s2)
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}
