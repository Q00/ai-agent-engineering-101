import glob,os,re
def run(args,kit):
    name=str(args.get('name') or '')
    if not re.fullmatch(r'[a-z0-9_]+',name): return {'error':'bad name','found':[]}
    root=os.path.realpath('.')
    ps=[]
    for p in glob.glob('**/'+name+'/logic.py',recursive=True):
        if os.path.realpath(p).startswith(root+os.sep): ps.append(p)
    ps.sort()
    if not ps: return {'found':[],'length':0,'text':''}
    try: t=open(ps[0],encoding='utf-8').read()
    except OSError as e: return {'found':ps,'error':str(e)[:200]}
    s=max(0,int(args.get('start') or 0)); n=min(8000,max(1,int(args.get('n') or 5000)))
    return {'found':ps,'length':len(t),'text':t[s:s+n]}
