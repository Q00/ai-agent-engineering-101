import os
_C={}

def _build():
    s=None
    for p in ('data/sq_v6.py','./data/sq_v6.py'):
        if os.path.exists(p):
            s=open(p,encoding='utf-8').read();break
    if s is None:raise RuntimeError('sq_v6.py missing')
    a='    for pg in range(MAXP):'
    if a not in s:raise RuntimeError('loop_marker_missing')
    s=s.replace(a,'    for pg in range(1,MAXP+1):',1)
    b="        if new==0:raise Exception('no_progress pg=%d'%pg)"
    if b not in s:raise RuntimeError('noprogress_marker_missing')
    s=s.replace(b,'        if new==0:break',1)
    if 'short_page' in s:raise RuntimeError('stale_short_page')
    return s

def run(args,kit):
    if 'run' not in _C:
        ns={'__name__':'sq_v8'}
        exec(compile(_build(),'data/sq_v8_built.py','exec'),ns)
        _C['run']=ns['run']
    return _C['run'](args,kit)
