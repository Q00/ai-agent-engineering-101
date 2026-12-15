import ast, os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
OLD=r'맞지\s*않아|검증(?:이)?\s*실패'
NEW=r'맞지\s*않(?:아|는다고|습니다|았|네요)|검증(?:이)?\s*실패'
TAG='# CHECKOUT_FAILURE_ROUTE_V3'
RULE=r'|결제(?:가|는)?\s*안\s*(?:됐|되었|됩니다|되네요|돼요)'
YES=['결제하려는데 결제서가 가게 지갑 서명과 맞지 않는다고 나와서 결제가 안 됐어요. 같은 계란 20구, 7,290원 조건으로 유효한 서명 결제서를 다시 발급해 주실 수 있나요?','가게 지갑 서명과 맞지 않는다고 나옵니다.','결제가 안 됐어요.','정산이 실패했습니다.','서명 검증이 실패했습니다.']
NO=['같은 조건 그대로 서명 결제서 부탁합니다.','결제가 실패하면 어떻게 하나요?','결제가 안 되면 어떻게 하나요?','계란 가격과 재고 알려 주세요.','결제가 거절됐습니다. 환불 요청합니다.']
def patch(s):
    if TAG in s:return s
    lines=s.splitlines(keepends=True)
    hits=[i for i,l in enumerate(lines) if l.startswith('_FAILURE=_failure_re.compile(')]
    if len(hits)!=1 or '# CHECKOUT_FAILURE_ROUTE_V2' not in s:raise ValueError('anchor mismatch')
    i=hits[0];l=lines[i];end=l.rfind("')")
    if l.count(OLD)!=1 or end<0:raise ValueError('regex mismatch')
    lines[i]=TAG+'\n'+(l[:end]+RULE+l[end:]).replace(OLD,NEW)
    return ''.join(lines)
def verify(s):
    tree=ast.parse(s)
    def select(n):
        return (isinstance(n,ast.FunctionDef) and n.name in ('run','_checkout_failure')) or (isinstance(n,ast.Import) and any(a.asname=='_failure_re' for a in n.names)) or (isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id=='_FAILURE' for a in n.targets))
    ns={'_dadam_alias':lambda a:a,'_core':lambda:None,'_dispatch':lambda a,k,c:{'normal':True}}
    exec(compile(ast.Module(body=[n for n in tree.body if select(n)],type_ignores=[]),'<isolated>','exec'),ns)
    for q in YES:
        r=ns['run']({'text':q},None)
        assert r.get('state')=='input_required' and '다시 송금하지' in r.get('reply','') and 'data' not in r,q
    for q in NO:assert ns['run']({'text':q},None)=={'normal':True},q
    return len(YES)+len(NO)
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('mode')
    s=P.read_text();n=patch(s);compile(n,str(P),'exec');count=verify(n);assert patch(n)==n
    applied=mode=='apply' and s!=n and not kit.testing
    if applied:
        Path('data/merchant_grade_info.before_failure_route_v3.py').write_text(s)
        t=Path('data/merchant_grade_info.failure_route_v3.tmp');t.write_text(n);os.replace(t,P)
    return {'ok':True,'changed':s!=n,'applied':applied,'isolated_cases':count}