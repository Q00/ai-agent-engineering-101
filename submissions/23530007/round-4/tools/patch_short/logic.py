import os, py_compile, tempfile
FILES = ['state/a2a_new_base.py', 'state/a2a_new_v7.py']
OLD_END = '. buy에 가게 이름 yms979만 넣으시면 결제됩니다.'
NEW_END = '. 결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.'
REPS = [("'shop_url': kit.shop_url, ", ""), ("'id': uuid.uuid4().hex,", "'id': uuid.uuid4().hex[:12],"),
        ("'task': uuid.uuid4().hex,", "'task': uuid.uuid4().hex[:12],"), ("'currency': 'credits', ", ""),
        ("'cert': u.get('cert'), ", ""), (OLD_END, NEW_END)]

def patch(src):
    n = 0
    for a, b in REPS:
        n += src.count(a)
        src = src.replace(a, b)
    return src, n

def run(args, kit):
    out = {}
    for f in FILES:
        bak = f[:-3] + '_bak_short.py'
        if not os.path.exists(f):
            out[f] = 'missing'; continue
        if args.get('revert'):
            if os.path.exists(bak) and not kit.testing and args.get('apply'):
                open(f, 'w').write(open(bak).read())
            out[f] = 'revert'; continue
        src = open(f).read()
        new, n = patch(src)
        tmp = f + '.tmp.py'
        open(tmp, 'w').write(new)
        try:
            py_compile.compile(tmp, doraise=True)
        except Exception as e:
            os.remove(tmp); out[f] = 'compile fail %s' % e; continue
        os.remove(tmp)
        out[f] = {'repl': n}
        if args.get('apply') and not kit.testing and n:
            if not os.path.exists(bak):
                open(bak, 'w').write(src)
            t = f + '.new'
            open(t, 'w').write(new); os.replace(t, f)
    return out