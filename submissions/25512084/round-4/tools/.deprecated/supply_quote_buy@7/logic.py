import os
_C={}

def run(args,kit):
    if 'run' not in _C:
        for p in ('data/sq_v7.py','./data/sq_v7.py'):
            if os.path.exists(p):
                ns={'__name__':'sq_v7','__file__':p}
                exec(compile(open(p,encoding='utf-8').read(),p,'exec'),ns)
                _C['run']=ns['run']
                break
        else:
            raise RuntimeError('sq_v7.py missing')
    return _C['run'](args,kit)
