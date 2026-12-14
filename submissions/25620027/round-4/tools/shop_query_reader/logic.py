import fcntl
import hashlib
import json
import os
import re
import time
import unicodedata
import uuid

POLICY='mini-understanding-policy.json'
CATEGORIES=set('계란 우유 두유 요거트 김치 나물 채소 쌈채소 두부 콩나물 과일 곡물 쌀 생선 젓갈 반찬 소주 맥주 술 김 빵 라면 과자 즉석밥 즉석조리 음료 생수 커피 차 돼지고기 소고기 닭고기 조미료 휴지 가전 기타'.split())
NONSHOP=re.compile(r'환불|중복\s*송금|결제\s*취소|주문\s*취소|보증|서명.{0,20}(?:거절|오류|검증)')
OBVIOUS=re.compile(r'\bG[0-9a-f]{8}\b|맥주|소주|젓갈|우유|두유|요거트|치즈|김치|달걀|계란|쌀|김(?!치)|생수|취나물|고등어|가자미|두부|반찬|휴지|티비|tv',re.I)
TOO_GENERIC=re.compile(r'있나요|있어요|주세요|정말|감사|추천|안녕하세요|보여|품목|상품|찾고')
SAFE=re.compile(r'[가-힣A-Za-z0-9 \-]+')
SPACES=re.compile(r'\s+')
DIGEST=re.compile(r'[0-9a-f]{32}')


def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC',str(value or '')).casefold().split())


def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,UnicodeError,ValueError):return default


def policy(root):
    return read(root/POLICY,{})


def write(path,value):
    staged=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    try:
        with staged.open('x',encoding='utf-8') as out:
            json.dump(value,out,ensure_ascii=False,separators=(',',':'))
        staged.replace(path)
    finally:staged.unlink(missing_ok=True)


def app_log(root,reply):
    with (root/'mini-understanding-events.jsonl').open('a',encoding='utf-8') as out:
        out.write(json.dumps(reply,ensure_ascii=False,separators=(',',':'))+'\n')


def alias_matches(root,text,items):
    aliases=read(root/'lexicon.json',{}).get('aliases') or {}
    spoken=normalized(text)
    for word in sorted(aliases,key=len,reverse=True):
        a=aliases[word]
        if isinstance(a,dict) and a.get('active') is True and a.get('sku') in items and normalized(word) in spoken:
            return word,a['sku']
    return None


def known_text(text,root,items,choose,matcher):
    alias=alias_matches(root,text,items)
    if alias:return 'rules',alias
    if NONSHOP.search(text) or OBVIOUS.search(text):return 'rules',None
    _,available,groups=choose(text,list(items.values()),matcher,items.values())
    if available or any(re.search(re.escape(label),text,re.I) for label in groups):return 'rules',None
    return None,None


def learned(row,scope):
    term=normalized(row.get('item'))
    category=row.get('category')
    if (not 2<=len(term)<=36 or not SAFE.fullmatch(term) or TOO_GENERIC.search(term)
            or category not in CATEGORIES or category=='기타' or row.get('sold_category') is not True):
        return None,None
    if category not in scope:return None,None
    return term,category


def learned_matches(root,text):
    table=read(root/'mini-understanding'/'lexicon.json',{}).get('entries') or {}
    value=normalized(text)
    for expression in sorted(table,key=len,reverse=True):
        item=table[expression]
        if expression in value and item.get('active') and item.get('category') in CATEGORIES:
            return {'item':expression,'category':item['category'],'sold_category':True,'quantity':1,
                    'pack':None,'grade':None,'life_hours':None,'use':None,'alternative_categories':[]}
    return None


def remember(root,task,row,catalog_has_category,now):
    expression,category=learned(row,catalog_has_category)
    if not expression:return False
    directory=root/'mini-understanding'
    path=directory/'lexicon.json'
    tag=hashlib.sha256(task.encode()).hexdigest()[:24]
    with (directory/'lexicon.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        data=read(path,{'pending':{},'entries':{}})
        existing=data['entries'].get(expression)
        if existing:return existing.get('category')==category
        pending=data['pending']
        if len(pending)>=300 and expression not in pending:return False
        evidence=pending.setdefault(expression,{})
        seen=evidence.setdefault(category,[])
        if tag not in seen:seen.append(tag)
        if len(evidence)!=1 or len(seen)<3:
            write(path,data)
            return False
        data['entries'][expression]={'category':category,'active':True,'at':now,'evidence_count':len(seen)}
        pending.pop(expression,None)
        write(path,data)
        with (root/'mini-understanding-lexicon-events.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'at':now,'expression':expression,'category':category,
                                'independent_inquiries':len(seen)},ensure_ascii=False)+'\n')
        return True


def model_card(card):
    conds=card.get('conds') or {}
    return {key:value for key,value in (
        ('s',card.get('top3_skus')),('d',card.get('due')),('a',card.get('avoid')),
        ('p',int('small' in conds)),('c',int(bool(card.get('never_c') or 'noC' in conds))),
        ('m',card.get('median_price'))) if value}


def short_request(text):
    sentences=re.split(r'(?<=[.!?。！？])\s+|\n+',text.strip())
    compacted=(' '.join(sentence.split()) for sentence in sentences)
    return ' '.join(dict.fromkeys(s for s in compacted if s))[:700]


def dispatch(root,text,card=None,with_preferences=False):
    def answer(outcome,items,prefs=None):
        return (outcome,items,prefs or {}) if with_preferences else (outcome,items)
    directory=root/'mini-understanding'
    if not (directory/'in').is_dir():return answer('service_missing',[])
    tag=uuid.uuid4().hex
    forced=read(root/'mini-understanding-b-131.json',{}).get('enabled') is True
    personal=forced or (with_preferences and card is not None)
    deadline=time.time()+(2.48 if personal else 1.98)
    req=directory/'in'/(tag+'.json')
    response=directory/'out'/(tag+'.json')
    try:
        write(req,{'id':tag,'deadline':deadline,'text':short_request(text),**({'arm':'B','card':model_card(card or {})} if personal else {})})
        while (remaining:=deadline-time.time())>0:
            data=read(response,{})
            if data and data.get('id')==tag:
                items=data.get('items')
                if isinstance(items,list) and len(items)<=6 and time.time()<deadline:
                    return answer(str(data.get('result','invalid')),items,data.get('preferences'))
                break
            time.sleep(min(.026,remaining))
        return answer('timeout',[])
    finally:
        req.unlink(missing_ok=True)
        try:response.unlink(missing_ok=True)
        except PermissionError:pass


def run(args,kit):
    return {'mode':'deterministic catalog and learned aliases before a time-bounded JSON parser'}
