import ast
import re
import threading
from pathlib import Path

TERMS = re.compile(r'환불|반품|환급|결제\s*취소')
POLICY = re.compile(r'(?:환불|반품|환급|결제\s*취소)\s*(?:가능\s*여부|조건|정책|규정|기간|수수료|기준)')
REQUEST = re.compile(r'(?:환불|반품|환급|결제\s*취소)\s*(?:을|를)?\s*(?:해\s*주|해\s*줘|해주세요|부탁|요청|하고\s*싶|받고\s*싶|처리\s*(?:해|부탁|요청))')
CASES = [
 ('문의재현','안녕하세요. 쓰던 스마트폰이 고장 나서 본체를 찾고 있어요. 지금 실제 판매 가능한 스마트폰 본체가 있나요? 모델명, 새 제품/중고 여부와 상태, 가격, 보증·반품 조건까지 알려 주세요. 케이스 같은 액세서리 말고 본체만요.', 'info'),
 ('정책문의','새청무 쌀 가격과 환불 규정 알려 주세요.', 'info'),
 ('실제요청','주문번호 1234, 반품해 주세요.', 'refund'),
 ('복합요청','반품 조건은 알겠습니다. 주문 1234 환불 부탁합니다. 새 결제서도 주세요.', 'refund'),
 ('결제취소','결제 취소해 주세요.', 'refund'),
 ('모호','반품 문의드립니다.', 'clarify'),
 ('정책과결제','반품 정책 알려주시고 지금 결제서도 부탁해요.', 'clarify_checkout'),
 ('일반','새청무 쌀 가격과 재고가 궁금합니다.', 'normal'),
]
CHECKOUT = re.compile(r'결제서|체크아웃|구매하겠|사겠습니다|살게|결제하겠')

def candidate(text):
    if REQUEST.search(text): return 'refund', False
    if TERMS.search(text):
        if TERMS.search(POLICY.sub('', text)): return 'clarify', False
        if CHECKOUT.search(text): return 'clarify_checkout', False
        return 'info', False
    return 'normal', True

def compare(source):
    tree=ast.parse(source)
    matches=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='answer' and any(isinstance(x,ast.Name) and x.id=='REFUND_RE' for x in ast.walk(n))]
    patterns=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='REFUND_RE' for t in n.targets)]
    if len(matches)!=1 or len(patterns)!=1: return {'ok':False,'reason':'wrapper_shape_changed'}
    saved=[]
    def downstream(a,k):
        saved.append(True)
        return {'reply':'stub','state':'completed','data':{'signed_stub':True}}
    env={'_AH':downstream,'_TLS':threading.local(),'_re2':re}
    exec(compile(ast.Module(body=patterns+matches,type_ignores=[]),'<isolated refund wrapper>','exec'),env)
    rows=[]
    for title,text,expected in CASES:
        saved.clear()
        result=env['answer']({'text':text},None)
        action, allow=candidate(text)
        rows.append({'case':title,'expected':expected,'current_refund_reply':result.get('reply','').startswith('환불·취소 요청'),'current_calls_downstream':bool(saved),'current_returns_data':bool(result.get('data')),'candidate':action,'candidate_allows_checkout_path':allow,'pass':action==expected and allow==(expected=='normal')})
    return {'ok':all(x['pass'] for x in rows),'cases':rows,'production_changed':False}

def run(args,kit):
    return compare(Path('data/merchant_core.py').read_text(encoding='utf-8'))
