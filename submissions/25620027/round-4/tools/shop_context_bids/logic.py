import re
import runpy
from pathlib import Path

SKU=re.compile(r'(?<![\w])S\d{5}(?![\w])',re.I)
CURRENT=r'사겠습니다|살게|살래|바로\s*사|구매|판매\s*가능|세트당|개당|지불|원\s*에|credits?\s*에|제안|드릴'
PAST=r'샀|구입했|구매했|구매한|지불했|팔았|거래했|이전|예전|지난|과거'
MONEY=r'(?:원|credits?)(?![A-Za-z])'
TOTAL=r'총액|합계|총합|묶음으로\s*\d'

def load(name):
    here=Path(__file__).resolve().parent
    for root in (here.parent,here.parent.parent):
        p=root/name/'logic.py'
        if p.is_file(): return runpy.run_path(str(p))
    raise FileNotFoundError(name)

def keys(rows):
    if isinstance(rows,dict):
        if 'sku' in rows: rows=[rows]
        else: rows=rows.get('rows',rows.get('items',list(rows)))
    if isinstance(rows,str): rows=[rows]
    out=set()
    for row in rows or []:
        if isinstance(row,(tuple,list)) or isinstance(row,dict) and 'sku' not in row:
            out.update(keys(row))
        else:
            out.add(str(row.get('sku','') if isinstance(row,dict) else row).upper())
    return out

def context_terms(text,sku,items,parse,prior_rows,groups=None):
    text=str(text or '')
    target=str(sku or '').upper()
    strict=load('shop_scoped_bids')['terms_for'](text,target,items,parse)
    if strict.get('bid') is not None or strict.get('grade_bids'): return strict
    if not SKU.fullmatch(target) or keys(prior_rows)!={target}: return strict
    if groups and keys(groups)!={target}: return strict
    if any(m.group().upper()!=target for m in SKU.finditer(text)): return strict
    if not re.search(MONEY,text,re.I) or not re.search(CURRENT,text,re.I): return strict
    if re.search(TOTAL,text) and not re.search(r'(?:세트당|개당|단가)\s*[:：]?\s*\d',text): return strict
    if re.search(r'예산|상한|최대',text) and not (re.search(r'[ABC]\s*등급',text,re.I) and re.search(r'지불|사겠습니다|살게',text)): return strict
    clauses=re.split(r'[;!?\n]|(?<!\d)[,.]|[,.](?!\d)',text)
    if not any(re.search(MONEY,c,re.I) and re.search(CURRENT,c,re.I) and not re.search(PAST,c) for c in clauses): return strict
    if any(re.search(MONEY,c,re.I) and re.search(PAST,c) for c in clauses): return strict
    catalog=items or []
    if isinstance(catalog,dict): catalog=catalog.get('items',catalog)
    if isinstance(catalog,dict): catalog=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'name':v} for k,v in catalog.items()]
    for item in catalog:
        if not isinstance(item,dict) or str(item.get('sku','')).upper()==target: continue
        name=item.get('name')
        if not isinstance(name,str) or not name.strip(): continue
        ref=r'(?<!\w)'+re.escape(name.strip())+r'(?=$|\W|을|를|은|는|도|으로|로)'
        for c in clauses:
            for hit in re.finditer(ref,c,re.I):
                after=c[hit.end():]
                if re.match(r'\s*(?:을|를|은|는|도|으로|로)?\s*(?:[:：]|\d|[ABC]\s*등급|구매|살|사겠|판매|지불)',after,re.I): return strict
    return parse(text)

def run(args,kit):
    mod=load('shop_bargain')
    parse=mod.get('terms') or (lambda text:mod['run']({'op':'terms','text':text},kit))
    return context_terms(args.get('text'),args.get('sku'),args.get('items'),parse,args.get('prior_rows'),args.get('groups'))
