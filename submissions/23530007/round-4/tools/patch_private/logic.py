import os, shutil

FILES = ['state/a2a_new_base.py', 'state/a2a_new_v7.py']
OLD = "'warranty_hours': _wh(u)}"
NEW = "'warranty_hours': _wh(u), 'private': True}"

def _patch(src):
    lines = src.split('\n')
    hits = []
    for i, ln in enumerate(lines):
        if "'currency': 'credits'" in ln and OLD in ln and "'private'" not in ln:
            lines[i] = ln.replace(OLD, NEW)
            hits.append(i)
    return '\n'.join(lines), hits

def run(args, kit):
    out = {}
    if args.get('revert'):
        for f in FILES:
            b = f[:-3] + '_bak_priv.py'
            if not os.path.exists(b):
                out[f] = 'no backup'; continue
            compile(open(b, encoding='utf-8').read(), b, 'exec')
            if not kit.testing:
                shutil.copyfile(b, f + '.tmp'); os.replace(f + '.tmp', f)
            out[f] = 'reverted'
        return out
    for f in FILES:
        src = open(f, encoding='utf-8').read()
        if "'private': True" in src:
            out[f] = {'already': True}; continue
        new, hits = _patch(src)
        compile(new, f, 'exec')
        out[f] = {'lines': hits}
        if len(hits) != 1:
            out[f]['skip'] = 'expected 1 hit'; continue
        if args.get('apply') and not kit.testing:
            shutil.copyfile(f, f[:-3] + '_bak_priv.py')
            with open(f + '.tmp', 'w', encoding='utf-8') as fh:
                fh.write(new)
            os.replace(f + '.tmp', f)
            out[f]['written'] = True
    return out
