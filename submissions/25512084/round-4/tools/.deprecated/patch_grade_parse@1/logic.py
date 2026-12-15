import os,re

OLD="    gm=re.search(r'(?:등급|grade)\\s*[:：]?\\s*([ABC])|([ABC])\\s*등급',q,re.I)\n    grade=next((x.upper() for x in (gm.groups() if gm else ()) if x),None)"
NEW="    grade=_pick_grade(q)"

FN=r'''
NEGCTX=('안 ','않','제외','말고','빼고','싫','별로','아니','불필요','필요없','필요 없','없','노','패스','skip')


def _pick_grade(q):
    toks=[]
    for mm in re.finditer(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',str(q or ''),re.I):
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

def _preview(q):
    toks=[]
    for mm in re.finditer(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',str(q or ''),re.I):
        toks.append((mm.start(),mm.end(),(mm.group(1) or mm.group(2)).upper()))
    if not toks:return None
    pos=[]
    for st,en,g in toks:
        ctx=str(q)[max(0,st-18):st]+' '+str(q)[st:en+22]
        if any(n in ctx for n in ('안 ','않','제외','말고','빼고','싫','별로','아니','불필요','필요없','필요 없','없','노','패스','skip')):continue
        pos.append((st,g))
    return pos[-1][1] if pos else toks[-1][2]


def run(args,kit):
    p='data/merchant_core.py'
    if not os.path.exists(p):
        return {'ok':False,'error':'no file'}
    src=open(p,encoding='utf8').read()
    already=('def _pick_grade(' in src)
    found=src.count(OLD)
    mode=str((args or {}).get('mode') or 'apply')
    if already and found==0:
        return {'ok':True,'already':True,'replaced':0,'compile_error':None}
    out=src.replace(OLD,NEW)
    if not already and 'def _pick_grade(' not in out:
        out=out+'\n'+FN
    try:
        compile(out,'merchant_core.py','exec')
        ce=None
    except SyntaxError as e:
        ce=str(e)
    res={'ok':ce is None,'found':found,'replaced':max(0,src.count(OLD)) if ce is None else 0,'already':already,'compile_error':ce,'mode':mode}
    if mode=='dry_run' or ce is not None:
        return res
    tmp=p+'.tmp'
    with open(tmp,'w',encoding='utf8') as f:f.write(out)
    os.replace(tmp,p)
    res['written']=True
    return res
