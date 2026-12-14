import re

def _specs(s):
    return {re.sub(r'\s+','',m.group(0).lower()).replace('그램','g').replace('킬로그램','kg').replace('×','x').replace('*','x') for m in re.finditer(r'\d+(?:\.\d+)?\s*(?:kg|킬로그램|그램|g|개입|봉입|팩입|개|봉|팩)(?:\s*[xX×*]\s*\d+\s*(?:개|봉|팩)?)?',str(s),re.I)}

def same_use(c, missing):
    text=str(c.get('t') or '')
    if re.search(r'대체\s*(?:는|품)?\s*(?:안|싫|필요\s*없)|다른\s*상품\s*(?:은|은요)?\s*(?:안|싫|필요\s*없)',text): return None
    try:
        rows=(globals().get('pdict') or (lambda:{ }))().get('skus') or {}
        if not isinstance(rows,dict): return None
        def group(row):
            return str(row.get('category') or row.get('product_group') or row.get('group') or row.get('family') or '').strip().casefold()
        requested=[]
        for m in missing:
            m=str(m).strip().casefold()
            if not m: continue
            for sku,row in rows.items():
                if not isinstance(row,dict): continue
                name=str(row.get('name') or row.get('product_name') or '').strip().casefold()
                if m==str(sku).casefold() or (name and (m==name or m in name)): requested.append(row)
        groups={group(r) for r in requested}
        if not groups or '' in groups or len(groups)!=1: return None
        wanted=next(iter(groups)); specs=_specs(text)
        # Unstructured qualitative size or quantity requirements cannot be verified safely.
        if re.search(r'소포장|대용량|소용량|낱개|묶음|작은\s*포장|큰\s*포장',text) and not specs: return None
        for x in c.get('lines',[]):
            if x.get('grade') not in ('A','B') or not x.get('units'): continue
            row=rows.get(x.get('sku'))
            if not isinstance(row,dict) or group(row)!=wanted: continue
            details=' '.join(str(row.get(k) or '') for k in ('name','product_name','spec','size','unit','packaging','capacity','pack_size'))
            if not specs.issubset(_specs(details)): continue
            return x
    except (TypeError,ValueError,AttributeError): return None
    return None

_path='tools/replyform/logic.py'
with open(_path,encoding='utf-8') as _f: _src=_f.read()
_start=_src.index('def same_use(c, missing):')
_end=_src.index('\ndef bundle_line(',_start)
exec(compile(_src[:_start]+_src[_end:],_path,'exec'),globals())
def run(args,kit): return {'ok':True,'tool':'replyform','has':['compose']}
