import os,re

OLD_G="    gm=re.search(r'(?:등급|grade)\\s*[:：]?\\s*([ABC])|([ABC])\\s*등급',q,re.I)\n    grade=next((x.upper() for x in (gm.groups() if gm else ()) if x),None)"
NEW_G="    grade=_pick_grade(q)"
OLD_C="COND=re.compile(r'(이면|라면|경우|조건|아니|말고|제외)',re.I)"
NEW_C="COND=re.compile(r'(이면|라면|경우|아니|말고|제외)',re.I)"

FN=r'''
NEGCTX=('안 ','않','제외','말고','빼고','싫','별로','아니','불필요','필요없','필요 없','없','노','패스','skip')


def _pick_grade(q):
    toks=[]
    for mm in re.finditer(r'(?:등급|grade)\\s*[:：]?\\s*([ABC])|([ABC])\\s*등급',str(q or ''),re.I):
        g=(mm.group(1) or mm.group(2)).upper()
        toks.append((mm.start(),mm.end(),g))
    if not toks:return None
    pos=[]
    for st,en,g in toks:
        ctx=str(q)[max(0,st-18):st]+' '+str(q)[st:en+22]
        if any(n in ctx for n in NEGCTX):continue
        pos.append((st,g))
    if pos:return pos[-1][1]
    return toks[-1][2]
'''


def _apply(p,repl,append=None):
    if not os.path.exists(p):
        return {'file':p,'ok':False,'error':'no file'}
    src=open(p,encoding='utf8').read()
    out=src
    n=0
    for old,new in repl:
        n+=out.count(old)
        out=out.replace(old,new)
    if append and append.strip()[:30] not in out and 'def _pick_grade(' not in out:
        out=out+'\n'+append
    try:
        compile(out,os.path.basename(p),'exec');ce=None
    except SyntaxError as e:
        ce=str(e)
    r={'file':p,'ok':ce is None,'replaced':n,'compile_error':ce}
    if ce is None and out!=src:
        with open(p,'w',encoding='utf8') as f:f.write(out)
        r['written']=True
    return r


def run(args,kit):
    mode=str((args or {}).get('mode') or 'apply')
    res={'mode':mode,'files':[]}
    core=_apply('data/merchant_core.py',[(OLD_G,NEW_G)],FN)
    res['files'].append(core)
    v59=_apply('data/merchant_v59.py',[(OLD_C,NEW_C)])
    res['files'].append(v59)
    res['ok']=all(f.get('ok') for f in res['files'])
    return res
