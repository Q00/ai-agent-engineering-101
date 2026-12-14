import re

def _chwi_pack(c,o):
    text=str(c.get('t') or '')
    if '취나물' not in str(o.get('name') or '') or not re.search(r'포장|소포장|중량|무게|용량|몇\s*(?:g|kg|그램|개|봉|팩)|\d\s*(?:g|kg|그램)',text,re.I): return ''
    try:
        db=(globals().get('pdict') or (lambda: {}))() or {}
        row=(db.get('skus') or {}).get(o.get('item') or o.get('sku')) or {}
        s=' '.join(str(row.get(k) or '') for k in ('name','product_name','spec','size','unit','packaging'))
        m=re.search(r'\d+(?:\.\d+)?\s*(?:kg|그램|킬로그램|g|개입|봉입|개|봉|팩)(?:\s*[xX×*]\s*\d+\s*(?:개|봉|팩)?)?',s,re.I)
        return ' · 판매 단위당 ' + m.group(0).strip() if m else ' · 포장량 미확인'
    except (TypeError,AttributeError,ValueError): return ' · 포장량 미확인'

def _patch(source):
    old=' · 예약 수량 1개\\n결제는 buy('
    new=' · 예약 수량 1개{_chwi_pack(c,o)}\\n결제는 buy('
    if source.count(old)!=1: raise ValueError('replyform quote line mismatch')
    return source.replace(old,new,1)

_path='tools/replyform/logic.py'
with open(_path,encoding='utf-8') as _f: _src=_f.read()
if 'def _chwi_pack(c,o):' in _src: raise RuntimeError('candidate recursion prevented')
exec(compile(_patch(_src),_path,'exec'),globals())
def run(args,kit): return {'ok':True,'tool':'replyform','has':['compose']}
