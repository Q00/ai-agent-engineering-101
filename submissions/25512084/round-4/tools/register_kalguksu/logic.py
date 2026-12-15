import ast,re
from pathlib import Path
P=Path('data/merchant_switch.py')
RULES=[(" '생수':'생수','몽베스트':'생수',", " '생수':'생수','몽베스트':'생수',\n '칼국수':'칼국수',"),("_LABELS={'새청무'", "_LABELS={'마녀바스켓':'마녀바스켓','새청무'")]

def patch(src):
    for a,b in RULES:
        if src.count(b)==1: continue
        if src.count(a)!=1: raise ValueError('unexpected_source')
        src=src.replace(a,b,1)
    return src

def validate(src):
    compile(src,str(P),'exec')
    tree=ast.parse(src); wanted={'SYN','_LABELS','_SIZES','_sizes','_kw','_named_unit'}
    parts=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in wanted) or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in wanted for t in n.targets))]
    ns={'re':re};exec(compile(ast.Module(body=parts,type_ignores=[]),str(P),'exec'),ns)
    class Core:
        @staticmethod
        def find_unit(inv,cn,sku,grade,now,budget):
            return next((r['sku'] for r in inv if r['sku'].lower()==sku and (not grade or r['grade']==grade)),None)
    find=ns['_named_unit']; stock=[dict(sku='G180066f2',name='[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)',grade='B'),dict(sku='rice',name='독도사랑 새청무 쌀 5kg',grade='B')]
    def ask(q, inv=stock,g='B'): return find(q,inv,{},0,g,None,Core)
    checks=[ask('마녀바스켓 군산 엄마손 칼국수 3인세트 B등급 1세트 재고, 가격, 소비기한만 알려주세요. 결제서 발급은 하지 말아 주세요.')=='G180066f2',ask('칼국수 B등급')=='G180066f2',ask('칼국수',g='A') is None,ask('칼국수',inv=stock[1:]) is None,ask('마녀바스켓 칼국수',inv=[dict(sku='other',name='다른상표 칼국수',grade='B')]) is None,ask('새청무 쌀 5kg')=='rice',ask('칼국수',inv=stock+[dict(sku='other',name='다른상표 칼국수',grade='B')]) is None]
    if not all(checks): raise ValueError('isolated_checks_failed:'+str(checks))
    return len(checks)

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'): raise ValueError('invalid_mode')
    if kit.testing and 'fixture' in args: src=args['fixture']
    else: src=P.read_text(encoding='utf-8')
    new=patch(src); checks=validate(new); changed=new!=src
    applied=changed and mode=='apply' and not kit.testing
    if applied:
        P.with_suffix('.py.kalguksu.bak').write_text(src,encoding='utf-8')
        tmp=P.with_suffix('.py.kalguksu.tmp');tmp.write_text(new,encoding='utf-8');tmp.replace(P)
    return dict(ok=True,changed=changed,applied=applied,isolated_checks=checks)
