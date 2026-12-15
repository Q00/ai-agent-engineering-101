import ast, os, json

P='data/merchant_core.py'
def _base():
    d=os.path.dirname(os.path.abspath(__file__))
    for _ in range(7):
        p=os.path.join(d,P)
        if os.path.exists(p): return p
        d=os.path.dirname(d)
    return P

def run(args,kit):
    p=args.get('path') or _base()
    if not os.path.exists(p):
        return {'ok':False,'error':'missing','path':p}
    src=open(p,encoding='utf-8',errors='replace').read()
    lines=src.splitlines()
    out={'ok':True,'path':p,'size':len(src),'lines':len(lines)}
    try:
        tree=ast.parse(src)
    except SyntaxError as e:
        return {'ok':False,'error':'syntax','detail':str(e),'size':len(src)}
    funcs=[]
    for n in tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
            funcs.append({'name':n.name,'line':n.lineno,'end_line':getattr(n,'end_lineno',n.lineno)})
    out['functions']=funcs
    dup={}
    for f in funcs:
        dup.setdefault(f['name'],[]).append(f['line'])
    out['duplicates']={k:v for k,v in dup.items() if len(v)>1}
    names=[n.name for n in tree.body if isinstance(n,ast.FunctionDef)]
    out['names']=names
    want=args.get('func') or 'answer'
    tail=[f for f in funcs if f['name']==want]
    if tail and args.get('show','both') in ('source','both'):
        f=tail[-1]
        mx=int(args.get('max_lines') or 80)
        out['tail']={'name':f['name'],'line':f['line'],'source':'\n'.join(lines[f['line']-1:min(f['end_line'],f['line']-1+mx)])}
    kws=['longq','넉넉','오래','더 긴','기한이 긴','여유']
    hits=[]
    for i,l in enumerate(lines,1):
        for k in kws:
            if k in l:
                hits.append({'line':i,'kw':k,'text':l.strip()[:160]})
                break
    out['longq_hits']=hits[:60]
    return out
