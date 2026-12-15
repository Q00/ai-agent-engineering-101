import re, importlib.util
from pathlib import Path
_CACHE=None
_BRAND_TEA=re.compile(r'담터\s*(?:(?:브랜드|제품|꺼|거)\s*)?둥[굴글]레|둥[굴글]레(?:\s*차)?(?:\s*50\s*T)?\s*(?:는\s*|를\s*)?담터|담터\s*(?:브랜드\s*)?(?:SKU\s*[:：]?\s*)?G0746760c',re.I)

def _load():
    global _CACHE
    for start in (Path.cwd(),Path(__file__).resolve().parent):
        for root in (start,*start.parents):
            p=root/'data'/'merchant_grade_info.py'
            if not p.is_file():continue
            stamp=(str(p),p.stat().st_mtime_ns)
            if _CACHE is not None and _CACHE[0]==stamp:return _CACHE[1]
            spec=importlib.util.spec_from_file_location('merchant_grade_info',p)
            m=importlib.util.module_from_spec(spec)
            exec(compile(p.read_text(),str(p),'exec'),m.__dict__)
            if not callable(m.run):raise RuntimeError('candidate missing run')
            _CACHE=(stamp,m);return m
    raise RuntimeError('candidate not found')

def _run(args,kit,load):
    try:
        if _BRAND_TEA.search(str(args.get('text') or '')):
            return {'reply':'담터 둥굴레차는 판매 가능 재고가 확인되지 않습니다. 동서 둥굴레차는 브랜드가 달라 대신 결제서를 발급하지 않았습니다. 동서 제품도 괜찮으시면 상품명을 따로 말씀해 주세요. 현재 재고와 조건을 확인해 드리겠습니다.','state':'input_required'}
        return load().run(args,kit)
    except Exception:return {'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}

def run(args,kit):return _run(args,kit,_load)
