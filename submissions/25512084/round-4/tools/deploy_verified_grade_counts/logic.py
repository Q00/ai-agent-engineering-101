from pathlib import Path
import ast, hashlib, re, os
ROOT=Path('data')
LIVE='merchant_grade_info.py'
CAND='merchant_grade_count_candidate.py'
BACK='merchant_grade_info_before_counts.py'
ALLOWED={'_parse_count_units','_count_snapshot','_annotate_counts'}

def digest(s):return hashlib.sha256(s.encode()).hexdigest()[:16]

def check(old,new):
    a=ast.parse(old);b=ast.parse(new)
    if len(b.body)!=len(a.body)+3:raise ValueError('unexpected module size')
    if {getattr(n,'name',None) for n in b.body[len(a.body):]}!=ALLOWED or any(not isinstance(n,ast.FunctionDef) for n in b.body[len(a.body):]):raise ValueError('unexpected helper set')
    for x,y in zip(a.body,b.body):
        if isinstance(x,ast.FunctionDef) and x.name=='_dispatch':
            if not isinstance(y,ast.FunctionDef) or y.name!=x.name or len(x.body)!=len(y.body):raise ValueError('dispatch shape')
            z=y.body[-2];w=x.body[-2]
            if not isinstance(z,ast.If) or not isinstance(w,ast.If) or ast.dump(z.test)!=ast.dump(w.test) or not isinstance(z.body[0],ast.Try):raise ValueError('quantity guard changed')
            q=z.body[0]
            if len(z.body)!=1 or len(q.body)!=1 or len(q.handlers)!=1 or q.orelse or q.finalbody or [ast.dump(n) for n in q.handlers[0].body]!=[ast.dump(n) for n in w.body]:raise ValueError('quantity fallback changed')
            expected=ast.parse('lines=_annotate_counts(lines,*_count_snapshot(kit))').body[0]
            if ast.dump(q.body[0])!=ast.dump(expected):raise ValueError('unexpected count hook')
            y.body[-2]=w
        if ast.dump(x)!=ast.dump(y):raise ValueError('unrelated change: '+str(getattr(x,'name',type(x).__name__)))
    ns={};exec(compile(new,'candidate','exec'),ns)
    sku='Gab7c8b3d';line=lambda g:f'계란 20구 | SKU {sku} | 가격 3700 | 등급 {g} | 소비기한 내일'
    sentinel={'reply':'기존 주문 위임','state':'completed'}
    class Core:
        def answer(self,a,k):return sentinel
    ns['_info']=lambda c,k,p,g=None:line(g) if g in ('B','C') else None
    calls=[]
    ns['_count_snapshot']=lambda k:(calls.append(True) or ({'u':(sku.lower(),'B',20),'v':(sku.lower(),'C',30),'w':(sku.lower(),'C',1)},10))
    if ns['_dispatch']({'text':sku+' C등급 한 팩 구매합니다'},object(),Core()) is not sentinel or calls:raise ValueError('single order delegation failed')
    query={'text':'한계란 20구 등급별 재고 수량 알려주세요.'}
    r=ns['_dispatch'](query,object(),Core())
    if r.get('data') or r.get('state')!='input_required' or r['reply'].count('유효 재고 1개')!=2 or len(calls)!=1:raise ValueError('quantity regression')
    def fail(k):raise ValueError('unstable')
    ns['_count_snapshot']=fail
    if '총수량은 확인되지 않았습니다' not in ns['_dispatch'](query,object(),Core())['reply']:raise ValueError('fallback regression')
    return ['scope','single_order_delegation','unsigned_counts','unstable_snapshot_fallback']

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply','rollback'):raise ValueError('invalid mode')
    if kit.testing and mode!='dry_run':raise ValueError('no writes in tests')
    live=ROOT/LIVE;backup=ROOT/BACK
    original=live.read_text();candidate=(ROOT/CAND).read_text()
    if original==candidate and mode!='rollback':return {'ok':True,'already_applied':True,'hash':digest(original)}
    old=backup.read_text() if mode=='rollback' else original
    tests=check(old,candidate)
    if mode=='rollback' and original!=candidate:raise ValueError('live differs from deployed candidate')
    target=old if mode=='rollback' else candidate
    if mode!='dry_run':
        if mode=='apply':
            if backup.exists() and backup.read_text()!=original:raise ValueError('backup conflict')
            if not backup.exists():
                with backup.open('x') as f:f.write(original)
        tmp=ROOT/(LIVE+'.tmp')
        with tmp.open('x') as f:f.write(target)
        try:
            if live.read_text()!=original:raise ValueError('live changed during operation')
            os.replace(tmp,live)
        finally:
            if tmp.exists():tmp.unlink()
    return {'ok':True,'mode':mode,'applied':mode!='dry_run','checks':tests,'before':digest(original),'after':digest(target)}
