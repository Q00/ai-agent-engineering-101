import re
import runpy

SKU=r'S\d{5}'
NUM=r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\s*[만천백](?:\s*\d+)?)*'
MONEY=NUM+r'\s*(?:원|credits?)(?![A-Za-z])'
OFFER=re.compile(r'^\s*[:：]?\s*(?:([ABC])\s*(?:등급)?\s*)?('+MONEY+r')\s*(?:에(?!서)(?=\s|[,.!?;]|$|구매|사|주|가능|해|살)|(?=\s*(?:제안|희망|드릴|지불)))',re.I)
BAD=re.compile(r'예산|최대|상한|범위|합계|총액|총합|표시가|정가|목록가|이전|예전|지난|과거|기존\s*견적|묶음\s*(?:가격|값)|budget|maximum|total|previous',re.I)
SPLIT=re.compile(r'\n|[;!?。；]|(?<!\d)[,.]|[,.](?!\d)')

def terms_for(text,sku,items,parse):
    target=str(sku).upper()
    if not re.fullmatch(SKU,target):
        return parse('')
    labels={}
    def add(label,key):
        if isinstance(label,str) and label.strip():
            labels.setdefault(label.strip().casefold(),set()).add(key)
    if isinstance(items,dict):
        items=items.get('items',items)
        if isinstance(items,dict):
            items=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'name':v} for k,v in items.items()]
    for item in items or []:
        if not isinstance(item,dict): continue
        key=str(item.get('sku','')).upper()
        if not re.fullmatch(SKU,key): continue
        add(item.get('name'),key)
        for alias in item.get('aliases') or []:
            add(alias,key)
    words=sorted((k for k in labels if not re.fullmatch(SKU,k,re.I)),key=len,reverse=True)
    refs=re.compile(r'(?<![\w])(?:'+ '|'.join([SKU]+[re.escape(w) for w in words])+r')(?![\w])',re.I)
    picked=[]
    for part in SPLIT.split(str(text or '')):
        hits=list(refs.finditer(part))
        amounts=list(re.finditer(MONEY,part,re.I))
        if not hits or not amounts: continue
        keys=[{h.group().upper()} if re.fullmatch(SKU,h.group(),re.I) else labels[h.group().casefold()] for h in hits]
        if len(amounts)==1 and len(set().union(*keys))>1: continue
        if re.match(r'^\s*(?:총합|합계|총액|예산|최대|상한|범위|표시가|묶음|이전|예전|과거|지난|budget|total)',part,re.I): continue
        for i,(h,key) in enumerate(zip(hits,keys)):
            if key!={target}: continue
            before=part[hits[i-1].end() if i else 0:h.start()]
            tail=part[h.end():hits[i+1].start() if i+1<len(hits) else len(part)]
            m=OFFER.match(tail)
            if not m or BAD.search(tail): continue
            # Qualifiers immediately before a product can describe its following amount.
            if BAD.search(before) and (i or not re.search(MONEY,before,re.I)): continue
            if re.match(r'^\s*(?:이하|이내|부터|까지|정도|[~～–])',tail[m.end():]): continue
            picked.append((m.group(1),m.group(2)))
    out=parse('')
    if not picked: return out
    out=dict(out)
    grades=dict(out.get('grade_bids') or {})
    for grade,money in picked:
        result=parse((grade.upper()+'등급 ' if grade else '')+money+'에 살게요')
        if grade: grades.update(result.get('grade_bids') or {})
        elif result.get('bid') is not None: out['bid']=result['bid']
    out['grade_bids']=grades
    return out

def run(args,kit):
    from pathlib import Path
    here=Path(__file__).resolve().parent
    candidates=[here.parent/'shop_bargain'/'logic.py',here.parent.parent/'shop_bargain'/'logic.py',Path('tools/shop_bargain/logic.py')]
    for p in candidates:
        if p.is_file():
            mod=runpy.run_path(str(p))
            parse=mod.get('terms')
            if not callable(parse): parse=lambda text:mod['run']({'op':'terms','text':text},kit)
            return terms_for(args.get('text'),args.get('sku'),args.get('items'),parse)
    return {'error':'shop_bargain unavailable'}
