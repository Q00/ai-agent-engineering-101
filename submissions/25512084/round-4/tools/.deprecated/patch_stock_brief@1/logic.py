import os, shutil

OLD="if (s,g.lower()) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g.lower())])"
NEW="if (s,g) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g)])"


def run(args, kit):
    args = args or {}
    path = args.get('path') or 'data/merchant_core.py'
    dry = bool(args.get('dry_run'))
    if not os.path.exists(path):
        return {'ok': False, 'error': 'missing', 'path': path}
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    found = src.count(OLD)
    out = {'path': path, 'found': found}
    if found == 0:
        out.update({'ok': False, 'applied': 0, 'compile_error': None})
        return out
    new = src.replace(OLD, NEW)
    try:
        compile(new, path, 'exec')
    except SyntaxError as e:
        out.update({'ok': False, 'applied': 0, 'compile_error': str(e)})
        return out
    if dry:
        out.update({'ok': True, 'applied': 0, 'dry_run': True, 'compile_error': None})
        return out
    bak = path + '.bak_brief'
    try:
        shutil.copyfile(path, bak)
    except Exception as e:
        out.update({'ok': False, 'applied': 0, 'error': 'backup:' + str(e)})
        return out
    tmp = path + '.tmp_brief'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, path)
    out.update({'ok': True, 'applied': found, 'compile_error': None, 'backup': bak})
    return out
