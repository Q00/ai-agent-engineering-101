import base64
import hashlib
import json
import re
from pathlib import Path

SIDE=re.compile(r'김치|나물|젓갈|반찬|절임')
ALCOHOL=re.compile(r'소주|맥주(?!\s*효모)|막걸리|와인|주류')
MILK_EXCLUDED=re.compile(r'빵|쿠키|과자|케이크|아이스크림|빙과|치즈|버터|분유')
CAT={
 '계란':r'계란|달걀|유정란|특란','우유':r'우유|멸균유','두유':r'두유|콩 음료','요거트':r'요거트|요구르트',
 '김치':r'김치|알타리','나물':r'나물|시금치|부추|취나물','채소':r'채소|야채|나물|시금치|부추',
 '쌈채소':r'쌈채소|상추|깻잎','두부':r'두부','콩나물':r'콩나물','과일':r'과일|사과|배|포도|귤',
 '곡물':r'쌀|곡물|잡곡|현미','쌀':r'쌀|백미|현미|곡물','생선':r'생선|가자미|고등어|갈치|연어|해산물',
 '젓갈':r'젓갈|명란젓|새우젓|오징어젓','반찬':SIDE.pattern,'소주':r'소주','맥주':r'맥주(?!\s*효모)',
 '술':ALCOHOL.pattern,'김':r'조미김|구운\s*김|도시락\s*김|돌김|김밥\s*김','빵':r'빵|베이커리|치아바타',
 '라면':r'라면|사발면|컵라면','과자':r'과자|쿠키|비스킷','즉석밥':r'즉석밥|햇반','즉석조리':r'즉석조리|볶음밥|밀키트',
 '음료':r'음료|주스|음용','생수':r'생수|샘물|물\s*\d+','커피':r'커피|카페라떼','차':r'둥굴레|허브차|녹차|차\s*\d+',
 '돼지고기':r'돼지|삼겹살|목살','소고기':r'소고기|한우|쇠고기','닭고기':r'닭고기|닭가슴살','조미료':r'조미료|간장|된장|소금',
 '휴지':r'휴지|화장지|티슈','가전':r'가전|텔레비전|(?:\bTV\b)|티비'
}
FOOD=set(CAT)-{'휴지','가전'}
FAMILIES=(frozenset({'우유','두유','요거트'}),frozenset({'김치','나물','젓갈','반찬'}),
          frozenset({'채소','쌈채소','나물'}),frozenset({'곡물','쌀','즉석밥'}),frozenset({'커피','차','음료'}))
CODES=re.compile(r'\bG[0-9a-f]{8}\b',re.I)
GRADE=re.compile(r'(?<![A-Za-z])(?:A\s*[·/,와]\s*B|B\s*[·/,와]\s*A|[ABC])\s*등급',re.I)
QTY=re.compile(r'(?<![\d~–-])(\d{1,2})\s*(?:판|개|팩|병|봉|통|세트|대|모)')
ALTERNATIVE_CUE=re.compile(r'대신|아니면|없으면|(?:도|라도)\s*(?:괜찮|가능)')
STRICT_ITEM=re.compile(r'만\s*(?:있|필요|사|원|구매)|다른\s*(?:건|것|품목|상품)\s*(?:은\s*)?(?:필요\s*없|안\s*사|제외)')
LIFE=re.compile(r'(?<!\d)(\d{1,3})\s*시간')
SMALL=re.compile(r'소포장|소량|작은\s*(?:것|단위|크기|포장)|혼자\s*먹')
FIELD='mini-understanding-policy.json'
SCOPES='mini-understanding-approval.json'


def kind_text(item):
    return str(item.get('category') or '')+' '+str(item.get('name') or '')


def category_matches(item,category):
    if category not in CAT:return False
    if category in FOOD and item.get('kind')!='food':return False
    if category not in FOOD and item.get('kind')=='food':return False
    full=kind_text(item)
    if category=='커피':
        name=str(item.get('name') or '')
        region=str(item.get('category') or '')
        return ('>음료>' in region and bool(re.search(r'커피|콜드\s*브루|아메리카노|카페라떼',name))
                and not re.search(r'커피\s*시럽|보리\s*커피|대체\s*커피|카페인없는차',name))
    if category=='생선' and re.search(r'멸치|건어물|마른\s*생선',full):return False
    if category=='우유' and MILK_EXCLUDED.search(full):return False
    return bool(re.search(CAT[category],full,re.I))


def related(a,b):
    return a not in ('술','소주','맥주') and b in FOOD and (a==b or any({a,b}<=family for family in FAMILIES))


def plans(rows,text,items):
    result=[]
    for r in rows:
        if not isinstance(r,dict) or type(r.get('sold_category')) is not bool:continue
        category=r.get('category')
        if category not in CAT:continue
        if not isinstance(r.get('item'),str) or r['item'].replace(' ','') not in text.replace(' ',''):continue
        matching={sku for sku,x in items.items() if category_matches(x,category)}
        model_quantity=r.get('quantity')
        count=next((int(num) for num in QTY.findall(text) if type(model_quantity) is int and int(num)==model_quantity),1)
        life=r.get('life_hours')
        life=life if type(life) is int and str(life) in LIFE.findall(text) else None
        stated=GRADE.search(text)
        if stated:
            letters=sorted(set(re.findall('[ABC]',stated[0].upper())))
            grade=''.join(letters) if len(letters)<=2 else None
        else:grade=None
        allowed_alts=[c for c in r.get('alternative_categories',[])
                      if related(category,c) and ALTERNATIVE_CUE.search(text) and not STRICT_ITEM.search(text)
                      and any(re.search(CAT[c],section,re.I)
                              for section in re.split(r'[.!?\n]',text) if ALTERNATIVE_CUE.search(section))]
        item={**r,'category':category,'quantity':count,'life_hours':life,'grade':grade,
              'pack':'small' if SMALL.search(text) else None,'alternative_categories':allowed_alts,
              'sold_category':bool(matching),'matching':matching}
        result.append(item)
    return result[:3]


def canonical(plans):
    lines=[]
    for r in plans:
        words=[r['category'],'결제서']
        q=r['quantity']
        if q>1:words.append(f'{q}개')
        if r['pack']=='small':words.append('소포장')
        if r['grade']:words.append(('A·B' if r['grade']=='AB' else r['grade'])+'등급만')
        if r['life_hours']:words.append(f"유통기한 {r['life_hours']}시간 이상")
        lines.append(' '.join(words))
    return ' · '.join(lines)


def payload(token):
    body=token.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))


def proofs(answer,task,plans,now):
    data=answer.get('data') or {}
    tickets=data.get('checkout_jwts') or []
    accepted=[]
    for rec in tickets:
        token=rec.get('checkout_jwt')
        try:
            part=payload(token)
            candidates=[r for r in plans if part['item'] in r['matching']]
            c=(part.get('cert') or {}).get('cert') or {}
            if part.get('task')!=task or part.get('unit')!=rec.get('unit') or not candidates:return None
            for r in candidates:
                g=r.get('grade')
                if g and part.get('claim') not in (('A','B') if g=='AB' else (g,)):continue
                hours=r.get('life_hours')
                if hours and (type(c.get('expires_at')) not in (int,float) or c['expires_at']<now+hours*3600):continue
                break
            else:return None
            accepted.append({'digest':hashlib.sha256(token.encode()).hexdigest(),'unit':part['unit'],
                             'sku':part['item'],'grade':part['claim'],'at':now,'task':task})
        except (ValueError,KeyError,IndexError,TypeError,AttributeError):
            return None
    return accepted


def authorizations(root,task,text,offers,now):
    try:
        if json.loads((root/FIELD).read_bytes()).get('enabled') is not True:return set()
        table=json.loads((root/SCOPES).read_bytes())
    except (OSError,ValueError,AttributeError):return set()
    fingerprint=hashlib.sha256(text.strip().encode()).hexdigest()
    return {o['digest'] for o in offers if isinstance(o,dict)
            and (entry:=table.get(o.get('digest'))) and entry.get('task')==task and entry.get('query')==fingerprint
            and now-70<=entry.get('at',0)<=now+2 and entry.get('unit')==o.get('unit')
            and entry.get('sku')==o.get('sku') and entry.get('grade')==o.get('grade')}


def run(args,kit):
    return {'mode':'catalog validation and exact task-scoped mini checkout'}
