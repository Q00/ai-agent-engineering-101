from pathlib import Path
import os,re
TAG='# CHECKOUT_FAILURE_ROUTE_V2'
ANCHOR='def run(args,kit):\n    args=_dadam_alias(args)'
BODY=r'''# CHECKOUT_FAILURE_ROUTE_V2
import re as _failure_re
_FAILURE=_failure_re.compile(r'결제(?:가|는|를|에서)?\s*(?:거절|실패)(?:됐|되었|되었습니다|했|했습니다|한|했어요)|(?:서명|지갑)[^.!?\n]{0,18}(?:불일치|맞지\s*않아|검증(?:이)?\s*실패)|정산(?:이|은|에서)?\s*(?:거절|실패)(?:됐|되었|했|했습니다)')

def _checkout_failure(args):
    q=str(args.get('text') or '')
    if _FAILURE.search(q) and not _failure_re.search(r'환불해|환불\s*(?:부탁|요청)|반품해',q):
        return {'reply':'결제가 거절되어 불편을 드려 죄송합니다. 이 메시지로는 실패 원인을 확인할 수 없어 새 결제서를 발급하지 않았습니다. 이미 송금했거나 송금 여부가 확실하지 않다면 다시 송금하지 말아 주세요. 확인을 원하시면 처음 결제서를 받은 A2A 대화에서 정산 응답에 표시된 실패 항목명만 알려주세요. 결제서 원문은 보내지 않으셔도 됩니다.','state':'input_required'}

'''

def patch(s):
    if TAG in s:return s
    if s.count(ANCHOR)!=1:raise ValueError('anchor mismatch')
    return s.replace(ANCHOR,BODY+'def run(args,kit):\n    recovery=_checkout_failure(args)\n    if recovery is not None:return recovery\n    args=_dadam_alias(args)')

def verify(s):
    import ast
    tree=ast.parse(s)
    select=lambda n: (isinstance(n,ast.FunctionDef) and n.name in ('run','_checkout_failure')) or (isinstance(n,ast.Import) and any(x.asname=='_failure_re' for x in n.names)) or (isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='_FAILURE' for x in n.targets))
    ns={'_dadam_alias':lambda a:a,'_core':lambda:None,'_dispatch':lambda a,k,c:{'normal':True}}
    exec(compile(ast.Module(body=[n for n in tree.body if select(n)],type_ignores=[]),'<isolated>','exec'),ns)
    f=ns['run']
    for q in ['결제서가 가게 지갑 서명과 맞지 않아 결제가 거절됐습니다. 유효한 가게 서명 결제서를 다시 발급할 수 있나요? 아니면 오늘은 구매하지 않겠습니다.','정산이 실패했습니다.','서명 검증이 실패했습니다.']:
        r=f({'text':q},object());assert r['state']=='input_required' and '다시 송금하지' in r['reply'] and 'data' not in r
    for q in ['같은 조건 그대로 서명 결제서 부탁합니다.','결제가 실패하면 어떻게 하나요?','계란 가격과 재고 알려 주세요.','결제가 거절됐습니다. 환불 요청합니다.']:
        assert f({'text':q},object())=={'normal':True}

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('mode')
    p=Path('data/merchant_grade_info.py');s=p.read_text();n=patch(s);compile(n,str(p),'exec');verify(n);assert patch(n)==n
    if mode=='apply' and n!=s and not kit.testing:
        Path('data/merchant_grade_info.before_failure_route.py').write_text(s)
        t=Path('data/merchant_grade_info.failure_route.tmp');t.write_text(n);os.replace(t,p)
    return {'ok':True,'changed':n!=s,'applied':mode=='apply' and n!=s and not kit.testing,'isolated_cases':7}