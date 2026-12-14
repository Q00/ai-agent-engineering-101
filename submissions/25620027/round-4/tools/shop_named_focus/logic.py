import re

CODE=re.compile(r'(?<![a-z0-9_])G[0-9a-f]{8}(?![a-z0-9_])',re.I)
STOP=re.compile(r'^(?:은|는|을|를|이|가)?\s*(?:말고|제외|필요\s*없|이미\s*샀|샀|산\s*뒤|구매했)')
def mention(pattern,text):
    return any(not STOP.match(text[m.end():]) for m in re.finditer(pattern,text,re.I))
def name_key(value):
    return re.sub(r'[^가-힣a-z0-9]','',str(value or '').casefold())

FOCUS_CLAUSES=re.compile(r'[.!?。\n](?!\d)')
FOCUS_GRADE=re.compile(r'(?<![a-z])([abc])\s*등급',re.I)
FOCUS_PRICE=re.compile(r'(?<!\d)(\d[\d,]*)\s*(?:원|credits|크레딧)',re.I)
FOCUS_REFUSED=re.compile(r'빼겠|(?:이번엔|이번에는).{0,7}안\s*살|사지\s*않|(?:은|는)\s*됐|제외|취소')
FOCUS_NAMES=((r'UCC\s*(?:하와이\s*)?코나\s*커피|하와이\s*코나\s*커피','G00c60e91','UCC 하와이 코나 커피'),
             (r'자반\s*고등어','G82c2dc86','자반고등어'),
             (r'실큰\s*두부','G5c96ee78','실큰두부'),
             (r'총각\s*김치','G02f9f99c','총각김치'),
             (r'한계란|유정란\s*20구','Gab7c8b3d','계란 20구'),
             (r'취나물','G159be1f8','취나물'))


def current_focus(text,rows):
    indexed={row['sku'].casefold():row for row in rows if row.get('sku')}
    clauses=[part.strip() for part in FOCUS_CLAUSES.split(text) if part.strip() and not FOCUS_REFUSED.search(part)]
    detected=[]
    for i,part in enumerate(clauses):
        names={m[0].casefold():m[0] for m in CODE.finditer(part) if not STOP.match(part[m.end():])}
        labels={sku.casefold():label for rule,sku,label in FOCUS_NAMES if mention(rule,part)}
        names.update({key:key[0].upper()+key[1:] for key in labels})
        for key,row in indexed.items():
            name=name_key(row.get('name'))
            if len(name)>=9 and name in name_key(part):names[key]=row['sku']
        if len(names)!=1:continue
        key,raw=next(iter(names.items()))
        if raw==part:continue
        chosen=part
        grade,price=FOCUS_GRADE.search(chosen),FOCUS_PRICE.search(chosen)
        if not (grade and price) and i+1<len(clauses):
            nxt=clauses[i+1]
            if FOCUS_GRADE.match(nxt) and FOCUS_PRICE.search(nxt):
                chosen+=' '+nxt
                grade,price=FOCUS_GRADE.search(chosen),FOCUS_PRICE.search(chosen)
        if grade and price:
            row=indexed.get(key,{})
            detected.append({'sku':row.get('sku') or raw,'label':labels.get(key) or row.get('name') or raw,
                             'text':chosen,'grade':grade[1].upper(),
                             'price':int(price[1].replace(',',''))})
    unique={entry['sku'].casefold():entry for entry in detected}
    return next(iter(unique.values())) if len(unique)==1 else None


def focus_text(target):
    text=re.sub(r"(\d+)\s*개입",r"\1입",target['text'])
    return f"{text} {target['grade']}등급만 {target['sku']}"

def run(args,kit):
    return {'focus':current_focus(str(args.get('text') or ''),[])}
