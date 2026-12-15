import os,re,hashlib
SOURCE='C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/evaluation/sales-readiness/final-concurrency-20251125T010847/checkout-source.py'
EXPECTED='df29c8d515bdb3cda4b60f42800bb2043c1080f7080404f4227a64a5e0f73656'

def run(a,k):
    text=a.get('text','') if isinstance(a,dict) else ''
    data=a.get('data') if isinstance(a,dict) else None
    if not isinstance(data,dict): data={}
    sku_data=data.get('sku') if isinstance(data.get('sku'),str) else None
    m=re.fullmatch(r'\s*(G[0-9a-f]{8})\s+(구매합니다|구매할게요)\s*',text)
    if not m:
        return {'state':'input_required','reply':'상품 SKU와 함께 “G00000000 구매합니다” 또는 “G00000000 구매할게요”처럼 정확히 말씀해 주세요. 상품 문의·가격 확인은 예약 없이 안내해 드립니다.'}
    sku_text=m.group(1)
    if sku_data and sku_data!=sku_text:
        return {'state':'rejected','reason':'task_sku_mismatch'}
    if not os.path.exists(SOURCE): return {'state':'rejected','reason':'v8_source_unavailable'}
    with open(SOURCE,'rb') as f: raw=f.read()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED: return {'state':'rejected','reason':'v8_source_hash_mismatch'}
    ns={}
    exec(compile(raw.decode('utf-8-sig'),SOURCE,'exec'),ns,ns)
    fn=ns.get('run')
    if not callable(fn): return {'state':'rejected','reason':'v8_run_unavailable'}
    return fn(a,k)
