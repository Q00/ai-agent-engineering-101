import ast,os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
RULE=r'|결제(?:가|는|에서)?\s*(?:오류|에러)(?:가\s*발생(?:했|했어요|했습니다|하여|해서)|\s*발생(?:했|했어요|했습니다|하여|해서)|\s*나서|\s*났(?:어요|습니다|고|다)?|\s*입니다)'
TAG='# CHECKOUT_FAILURE_ROUTE_V4'
YES=['결제가 오류 나서 돈이 안 나가고 쌀도 안 산 걸로 확인했어요.','결제에서 오류가 발생했습니다.','결제가 안 됐어요.','서명 검증이 실패했습니다.']
NO=['결제가 오류 나면 어떻게 하나요?','결제가 실패하면 어떻게 하나요?','결제가 오류 나서 환불 요청합니다.','계란 가격과 재고 알려 주세요.']
def patch(s):
 if TAG in s:return s
 lines=s.splitlines(keepends=True);hits=[i for i,l in enumerate(lines) if l.startswith('_FAILURE=_failure_re.compile(')]
 if len(hits)!=1:raise ValueError('anchor mismatch')
 i=hits[0];end=lines[i].rfind("')")
 if end<0:raise ValueError('regex mismatch')
 lines[i]=TAG+'\n'+lines[i][:end]+RULE+lines[i][end:];return ''.join(lines)
def verify(s):
 tree=ast.parse(s);selected=[]
 for n in tree.body:
  if isinstance(n,ast.Import) and any(a.asname=='_failure_re' for a in n.names):selected.append(n)
  if isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id=='_FAILURE' for a in n.targets):selected.append(n)
  if isinstance(n,ast.FunctionDef) and n.name=='_checkout_failure':selected.append(n)
 ns={};exec(compile(ast.Module(body=selected,type_ignores=[]),'<isolated>','exec'),ns)
 for q in YES:
  r=ns['_checkout_failure']({'text':q});assert r and r.get('state')=='input_required' and '다시 송금하지' in r['reply'] and 'data' not in r,q
 for q in NO:assert ns['_checkout_failure']({'text':q}) is None,q
 return len(YES)+len(NO)
def run(args,kit):
 mode=args.get('mode','dry_run');assert mode in ('dry_run','apply')
 s=P.read_text();n=patch(s);compile(n,str(P),'exec');count=verify(n);assert patch(n)==n
 applied=mode=='apply' and n!=s and not kit.testing
 if applied:
  Path('data/merchant_grade_info.before_failure_route_v4.py').write_text(s);t=Path('data/merchant_grade_info.failure_route_v4.tmp');t.write_text(n);os.replace(t,P)
 return {'ok':True,'changed':n!=s,'applied':applied,'isolated_cases':count}