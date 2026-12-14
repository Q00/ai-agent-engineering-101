def _excluded(text):
    t=str(text or '').casefold()
    found=[]
    # Only phrases explicitly marked as excluded are exclusions; requested products remain eligible.
    if ('멸균두부' in t or '상온두부' in t or '상온 멸균두부' in t or ('멸균' in t and '두부' in t)) and any(x in t for x in ('제외','빼','빼고','말고')): found.append('멸균두부')
    if '냉장두부' in t and any(x in t for x in ('냉장두부 제외','냉장두부는 빼','냉장두부 빼')): found.append('냉장두부')
    if ('두부 제외' in t or '두부는 빼' in t or '두부 빼' in t) and '멸균두부' not in found: found.append('두부')
    for k, words in {'김치':['김치 제외','김치는 빼','김치 빼'],'계란':['계란 제외','계란은 빼','계란 빼']}.items():
        if any(w in t for w in words): found.append(k)
    return found

def _is_excluded(lot, excluded):
    text=' '.join(str(lot.get(k,'')) for k in ('name','product_name','sku','category','product_group','attributes','storage')).casefold()
    for x in excluded:
        if x=='멸균두부' and '두부' in text and ('멸균' in text or '상온' in text): return True
        if x=='냉장두부' and '두부' in text and '냉장' in text: return True
        if x=='두부' and '두부' in text: return True
        if x in ('김치','계란') and x in text: return True
    return False

def choose_lot(lots, customer_text=''):
    excluded=_excluded(customer_text)
    return next((lot for lot in (lots or []) if not _is_excluded(lot, excluded)), None)

def run(args, kit):
    args=args or {}
    text=args.get('text') or args.get('customer_text') or args.get('message') or ''
    lots=args.get('lots') or args.get('candidates') or []
    chosen=choose_lot(lots,text)
    return {'excluded':_excluded(text),'chosen':chosen,'matched':chosen is not None}
