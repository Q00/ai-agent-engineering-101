from pathlib import Path
import ast
import re
OLD='    if base <= 0:\n        if qs and ns and (qs & ns):\n            return 60\n        return base\n'
NEW='    if base <= 0:\n        return base\n'

def patch(src):
    if src.count(OLD)==1:
        out=src.replace(OLD,NEW,1)
        compile(out,'merchant_v59.py','exec')
        return out,True
    if src.count(OLD)==0:
        node=[n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=='_score'][-1]
        if NEW in ast.get_source_segment(src,node):return src,False
    raise ValueError('unexpected score implementation')

def run(args,kit):
    if kit.testing and '_fixture' in args:
        src=args['_fixture']
        out,changed=patch(src)
        ns={'_OLD_SCORE':lambda q,n,s: 25 if '계란' in q and '등급란' in n else 0,'_SZRE':re.compile(r'(\d+)\s*(?:구|kg)')}
        exec(out,ns)
        score=ns['_score']
        return {'changed':changed,'unrelated':score('세탁세제 2kg','백미 2kg',''),'eggs':score('계란 40구','등급란 40구',''),'idempotent':not patch(out)[1]}
    mode=args.get('mode','dry_run')
    if mode not in ('apply','dry_run'):return {'ok':False,'error':'invalid mode'}
    p=Path('data/merchant_v59.py')
    try:
        src=p.read_text(encoding='utf8');out,changed=patch(src)
        if changed and mode=='apply':
            p.with_suffix('.py.identity.bak').write_text(src,encoding='utf8')
            t=p.with_suffix('.py.identity.tmp');t.write_text(out,encoding='utf8');t.replace(p)
        return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}
    except (OSError,ValueError,SyntaxError,IndexError) as e:return {'ok':False,'error':str(e)}