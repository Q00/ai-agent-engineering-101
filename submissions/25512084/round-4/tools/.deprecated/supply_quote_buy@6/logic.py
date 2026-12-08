import os
_CACHE={}

def _load():
    if 'run' in _CACHE:return _CACHE['run']
    for p in ('data/sq_v6.py','./data/sq_v6.py'):
        if os.path.exists(p):
            ns={'__name__':'sq_v6'}
            exec(compile(open(p,encoding='utf-8').read(),p,'exec'),ns)
            _CACHE['run']=ns['run']
            return ns['run']
    raise RuntimeError('sq_v6.py missing')

def run(args,kit):
    return _load()(args,kit)
