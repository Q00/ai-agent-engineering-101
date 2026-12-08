import os
def run(args,kit):
    p=str(args.get('path') or '').strip()
    assert p.startswith('data/') and '..' not in p, 'path must be data/...'
    t=str(args.get('text') or '')
    m=str(args.get('mode') or 'a')
    os.makedirs(os.path.dirname(p),exist_ok=True)
    with open(p,m,encoding='utf8') as f:
        f.write(t)
    s=open(p,encoding='utf8').read()
    return {'ok':True,'path':p,'size':len(s),'tail':s[-200:]}
