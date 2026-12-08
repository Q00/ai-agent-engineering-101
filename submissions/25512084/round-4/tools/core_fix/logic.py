import os, json, tempfile


def run(args, kit):
    p = args.get('path') or 'data/merchant_core.py'
    dry = bool(args.get('dry_run'))
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if False else None
    try:
        with open(p, 'r', encoding='utf8') as f:
            src = f.read()
    except OSError as e:
        return {'ok': False, 'error': 'read:' + str(e)}
    orig_len = len(src)
    fixed = []
    lines = src.split('\n')
    out = []
    for i, ln in enumerate(lines):
        if ln.strip() == ',' and (i == 0 or lines[i - 1].lstrip().startswith('return')):
            continue
        out.append(ln)
    new = '\n'.join(out)
    err = None
    try:
        compile(new, p, 'exec')
    except SyntaxError as e:
        err = 'syntax:%s:%s' % (e.lineno, e.msg)
    changed = new != src
    if not dry and changed and err is None:
        tmp = p + '.tmpfix'
        with open(tmp, 'w', encoding='utf8') as f:
            f.write(new)
        os.replace(tmp, p)
    return {'ok': err is None, 'changed': changed, 'orig_len': orig_len, 'new_len': len(new), 'compile_error': err, 'written': bool(not dry and changed and err is None)}
