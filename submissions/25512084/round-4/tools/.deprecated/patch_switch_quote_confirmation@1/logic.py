import ast, os
from pathlib import Path
P=Path('data/merchant_switch.py')
TAG='QUOTE_CONFIRM_CONDITION_V1'
ANCHOR='    if stale(q,mem,cn,inv):mem=None\n'
BLOCK='    # '+TAG+'\n    condition_q=re.sub(r"(?:같은\\s*조건(?:으로|에)|조건\\s*그대로|그\\s*조건으로)", " ", q) if mem else q\n    conditional=bool(COND.search(condition_q))\n'

def transform(src):
    if TAG in src:return src
    if src.count(ANCHOR)!=1 or src.count('not COND.search(q)')!=2:raise ValueError('unexpected switch source')
    return src.replace(ANCHOR,ANCHOR+BLOCK).replace('not COND.search(q)','not conditional')

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('mode')
    src=P.read_text(); out=transform(src); compile(out,str(P),'exec')
    node=next(n for n in ast.walk(ast.parse(out)) if isinstance(n,ast.FunctionDef) and n.name=='answer')
    assert sum(isinstance(n,ast.Name) and n.id=='conditional' and isinstance(n.ctx,ast.Load) for n in ast.walk(node))==2
    changed=out!=src
    if changed and mode=='apply':
        P.with_suffix('.quote_confirm.bak').write_text(src)
        tmp=P.with_suffix('.quote_confirm.tmp');tmp.write_text(out);os.replace(tmp,P)
    return dict(ok=True,changed=changed,applied=changed and mode=='apply')
