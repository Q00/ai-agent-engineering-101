import os
def run(args, kit):
    p = 'state/restock_v35.py'
    src = open(p, encoding='utf-8').read()
    lines = src.split('\n')
    old = lines[4]
    new = "_DONT = {'G0d8316fb', 'G11a4a7fe'}"
    if old.strip() == new:
        return {'ok': True, 'note': 'already', 'line': old}
    if not old.startswith('_DONT = {') or 'G045659e8' not in old:
        return {'ok': False, 'error': 'line 4 unexpected', 'line': old}
    lines[4] = new
    out = '\n'.join(lines)
    try:
        compile(out, p, 'exec')
    except Exception as e:
        return {'ok': False, 'error': 'compile ' + str(e)}
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'old': old, 'new': new}
    open('state/restock_v35_bak_dont.py', 'w', encoding='utf-8').write(src)
    tmp = p + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(out)
    os.replace(tmp, p)
    return {'ok': True, 'applied': True, 'old': old, 'new': new}