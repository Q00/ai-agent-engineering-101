import os,re,hashlib,json
SOURCE='C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/evaluation/sales-readiness/final-concurrency-20261125T010847/checkout-source.py'
EXPECTED='df29c8d515bdb3cda4b60f42800bb2043c1080f7080404f4227a64a5e0f73656'
PUB='C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/tools/publish_shop_card/logic.py'
PUB_EXPECTED='25312912df796ac6949bd0cb91a75f026aed18fe7a25eeef2fed9b0f78a819a7'
def refresh(k):
    if not os.path.exists(PUB): return None
    raw=open(PUB,'rb').read()
    if hashlib.sha256(raw).hexdigest()!=PUB_EXPECTED: return None
    ns={}; exec(compile(raw.decode('utf-8-sig'),PUB,'exec'),ns,ns)
    fn=ns.get('run')
    if not callable(fn): return None
    out=fn({},k)
    if not isinstance(out,dict) or out.get('ok') is not True: return None
    try: return json.load(open('card.json',encoding='utf-8'))
    except Exception: return None
def run(a,k):
    if k.testing: return {'state':'rejected','reason':'fixture_only_no_live_io'}
    text=a.get('text','') if isinstance(a,dict) else ''
    data=a.get('data') if isinstance(a,dict) and isinstance(a.get('data'),dict) else {}
    m=re.fullmatch(r'\s*(G[0-9a-f]{8})\s+(구매합니다|구매할게요)\s*',text)
    if not m:
        card=refresh(k)
        if isinstance(card,dict) and isinstance(card.get('products'),list):
            return {'state':'completed','reply':card.get('description','현재 인증된 재고 정보를 확인할 수 없습니다.'),'data':{'products':card['products']}}
        return {'state':'completed','reply':'현재 인증된 재고 정보를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.'}
    if isinstance(data.get('sku'),str) and data['sku']!=m.group(1): return {'state':'rejected','reason':'task_sku_mismatch'}
    if not os.path.exists(SOURCE): return {'state':'rejected','reason':'v8_source_unavailable'}
    raw=open(SOURCE,'rb').read()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED: return {'state':'rejected','reason':'v8_source_hash_mismatch'}
    ns={}; exec(compile(raw.decode('utf-8-sig'),SOURCE,'exec'),ns,ns)
    fn=ns.get('run')
    if not callable(fn): return {'state':'rejected','reason':'v8_run_unavailable'}
    out=fn(a,k); refresh(k); return out
