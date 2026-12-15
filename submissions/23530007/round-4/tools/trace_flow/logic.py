import traceback

class _K:
    def __init__(self, k):
        self._k = k
        self.testing = True
    def __getattr__(self, n):
        return getattr(self._k, n)

def run(args, kit):
    args = args or {}
    path = str(args.get('path') or 'state/a2a_new_base.py')
    if '..' in path or not (path.startswith('state/') or path.startswith('tools/')) or not path.endswith('.py'):
        return {'error': 'bad path'}
    texts = args.get('texts') or ['계란 있나요?']
    k = _K(kit)
    out = []
    for i, t in enumerate(texts[:6]):
        try:
            ns = {}
            exec(open(path, encoding='utf-8').read(), ns)
            lns = {}
            if '_lib' in ns:
                ns['_lib'](lns)
            fl = ns.get('_flow')
            a = {'text': t, 'data': {}, 'claimed_from': '추적손님%d' % i, 'task_id': 'tr%d' % i, 'context_id': 'tr%d' % i, 'history': []}
            r = fl(a, k, lns) if fl else ns['run'](a, k)
            out.append({'t': t, 'ok': True, 'r': str((r or {}).get('reply', r))[:120], 'st': (r or {}).get('state') if isinstance(r, dict) else None})
        except Exception:
            out.append({'t': t, 'ok': False, 'tb': traceback.format_exc()[-1500:]})
    return {'rows': out}
