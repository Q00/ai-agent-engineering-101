import ast, os, re
from pathlib import Path
P=Path('data/merchant_switch.py')
OLD="    _lq7=bool(re.search(r'넉넉|넥넥|넛넛|너너|더\\s*긴|길게|오래|여유|기한',q))"
NEW="    # SHELF_INTENT_V8: a date question alone is not a longest request\n    _lq7=bool(re.search(r'넉넉|넥넥|넛넛|너너|더\\s*긴|가장\\s*긴|길게|오래|여유|기한\\s*(?:이|은)?\\s*긴',q) and not re.search(r'(?:가장|제일)\\s*(?:이른|빠른|짧은)|최단|(?:이른|빠른|짧은)\\s*(?:소비기한|유통기한|기한)',q))"

def transform(s):
    if s.count(NEW)==1 and OLD not in s: return s
    if s.count(OLD)!=1 or 'SHELF_INTENT_V8' in s: raise ValueError('unexpected selector version')
    return s.replace(OLD,NEW,1)

def checks(s):
    fn=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='answer')
    n=next(n for n in fn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_lq7' for t in n.targets))
    code=compile(ast.Expression(n.value),'<shelf-selector>','eval')
    cases={'현재 가격과 소비기한만 알려주세요':False,'가격과 가장 이른 소비기한을 알려주세요':False,'오래 보관할 수 있게 기한이 넉넉한 상품':True,'가장 긴 소비기한은?':True,'여유가 있는지 비교하려고 제일 빠른 기한을 먼저 알려주세요':False,'최단 유통기한을 알려주세요':False,'소비기한이 긴 걸로요':True,'그 조건 그대로 결제서 주세요':False}
    for q,expected in cases.items():
        if eval(code,{'re':re,'q':q}) is not expected: raise ValueError('intent check failed: '+q)
    return len(cases)

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in {'dry_run','apply','selftest'}: raise ValueError('bad mode')
    if kit.testing or mode=='selftest':
        src='def answer(q):\n'+OLD+'\n    return _lq7\n'
        out=transform(src)
        assert transform(out)==out
        return {'ok':True,'tests':checks(out),'applied':False}
    src=P.read_text(encoding='utf-8')
    out=transform(src)
    compile(out,str(P),'exec')
    count=checks(out)
    changed=src!=out
    if changed and mode=='apply':
        backup=P.with_suffix('.py.shelf_v8.bak')
        tmp=P.with_suffix('.py.shelf_v8.tmp')
        backup.write_text(src,encoding='utf-8')
        tmp.write_text(out,encoding='utf-8')
        if P.read_text(encoding='utf-8')!=src: raise RuntimeError('concurrent source update')
        os.replace(tmp,P)
    return {'ok':True,'tests':count,'changed':changed,'applied':changed and mode=='apply'}