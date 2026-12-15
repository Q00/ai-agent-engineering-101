import importlib.util, os, sys, re

def _core():
    for start in (os.getcwd(),os.path.dirname(os.path.abspath(__file__))):
        d=start
        for _ in range(7):
            for p in (os.path.join(d,'data','merchant_core.py'),os.path.join(d,'merchant_core.py')):
                if not os.path.isfile(p):continue
                mt=os.stat(p).st_mtime_ns
                c=sys.modules.get('mcore')
                if c is not None and getattr(c,'__file__',None)==p and getattr(c,'_MT',None)==mt:return c
                s=importlib.util.spec_from_file_location('mcore',p)
                m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mcore']=m
                return m
            d=os.path.dirname(d)
    raise RuntimeError('core missing')

_MULTI=re.compile(r'등급별(?:로)?|등급마다|모든\s*등급|전\s*등급|전체\s*등급|등급\s*다(?=\s|$)|각\s*등급')
_SPLIT=re.compile(r'\s*(?:,|·|/| 그리고 | 및 )\s*')
_END=re.compile(r'\s*(?:각각|등급별(?:로)?|등급마다|모든\s*등급|전체\s*등급|각\s*등급|전\s*등급|등급\s*다|가격|재고|얼마|소비기한|남은|기한|있나요|알려|확인|결제서|[?!。]).*$')
_GRADE=re.compile(r'([ABC])\s*등급',re.I)
_CHAIN=re.compile(r'등급(?:\s*)(?:하고|이랑|과|와)\s*')
_BAD=re.compile(r'말고|제외|빼고|아닌|이하|이상|이내|예산|최대|최소|크레딧|\d\s*원|\d\s*(?:시간|일)')
_ALLOWED=re.compile(r'[가-힣A-Za-z0-9\s()\[\]+.%~\-]+')
_SKU=re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)
_SHOP_PREFIX=re.compile(r'^\s*다리아\s*(?:상점|상회)(?:님)?(?=\s|[:,.!?。])\s*[:,.!?。]?\s*')
_INFO_PREFIX=re.compile(r'^재고\s*정보(?:만|를)?\s*확인\s*(?:부탁드려요|부탁드립니다|해주세요|해\s*주세요)[.!?。]\s*')
_READ_PREFIX=re.compile(r'^\s*(?:(?:정보 조회만 합니다|구매하지 않으며 결제서는 발급하지 말아 주세요|정보만 확인할게요|구매하지 않고 결제서도 발급하지 마세요|구매하지 않고 가격과 소비기한 정보만 확인합니다)[.!?。]\s*){1,4}')
_WAIT={'reply':'지금 주문 확인이 지연되고 있습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
_ASK={'reply':'상품별 조건을 정확히 확인할 수 있도록 상품명·규격·원하시는 등급을 한 품목씩 말씀해 주세요. 결제서는 발급하지 않았습니다.','state':'input_required'}

def _clean(text):
    text=_READ_PREFIX.sub('',text,count=1)
    text=_SHOP_PREFIX.sub('',text,count=1)
    text=_READ_PREFIX.sub('',text,count=1)
    return _INFO_PREFIX.sub('',text,count=1)

class _ReadKit:
    def __init__(self,kit):self._kit=kit
    def __getattr__(self,k):
        if k in ('sign','sign_jwt','pay'):raise RuntimeError('information only')
        return getattr(self._kit,k)

def _sku(line):return re.search(r'\|\s*SKU\s+(G[0-9a-f]{8})',line,re.I)[1].lower()
def _canon_sku(s):return 'G'+s[1:].lower()

def _label(raw):
    ids=_SKU.findall(raw)
    if not ids:return _END.sub('',raw).strip()
    if len(ids)!=1:return ''
    tail=_END.sub('',raw[_SKU.search(raw).end():])
    gs=_GRADE.findall(tail)
    if len(gs)>1:return ''
    return _canon_sku(ids[0])+(' '+gs[0].upper()+'등급' if gs else '')

def _explicit_labels(text, ids):
    keys=[_canon_sku(m[0]) for m in ids]
    if not 2<=len(keys)<=4 or len(set(keys))!=len(keys) or _GRADE.search(text[:ids[0].start()]):return None
    labels=[]
    for i,m in enumerate(ids):
        tail=text[m.end():ids[i+1].start() if i+1<len(ids) else len(text)]
        grades=_GRADE.findall(tail)
        if len(grades)!=1:return None
        labels.append(keys[i]+' '+grades[0].upper()+'등급')
    return labels

def _info(core,kit,label,grade=None):
    gm=_GRADE.search(label)
    grade=grade or (gm[1] if gm else None)
    q=label+(' '+grade+'등급' if grade and not gm else '')+' 가격과 소비기한만 알려주세요. 결제서는 필요 없습니다.'
    try:
        r=core.answer({'text':q},_ReadKit(kit))
        if r.get('data') or r.get('state')=='completed':return None
        m=re.search(r'^([^\n|]+\|\s*SKU\s+G[0-9a-f]{8}\s*\|[^\n]+)',r.get('reply',''),re.I|re.M)
        if not m:return None
        line=m[1].removeprefix('알겠습니다. 결제서는 발급하지 않았습니다. ').split(' 결제를 원하시면')[0].split(' 결제를 원하실 때')[0]
        explicit=_SKU.search(label)
        if explicit and _sku(line)!=explicit[0].lower():return None
        if grade and not re.search(r'\|\s*등급\s+'+grade.upper()+r'\b',line):return None
        return line
    except Exception:return None

def _dispatch(args,kit,core):
    text=str(args.get('text') or '')
    multi_grade=bool(_MULTI.search(text))
    separate='각각' in text
    ids=list(_SKU.finditer(text))
    explicit_multi=len(ids)>1
    req=_sku_count_request(text,ids)
    if req:return _single_sku_count(core,kit,*req)
    # REFERENCED_GRADE_COUNT_V1
    if len(ids)==1 and len(text)<=460 and re.search(r'앞서\s*안내하신|방금\s*안내하신',text) and re.search(r'구매나\s*결제서(?:\s*발급)?\s*요청이\s*아닙니다',text) and not re.search(r'구매하겠|구매할게|사겠습니다|살게|결제하겠|결제할게|결제서.{0,12}(?:부탁|주세요)|예산|이하|이상|짜리|특가|임박',text):
        money=r'(?<![\d,.-])(?:[0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)'
        if re.search(money,text) and _GRADE.search(text):
            cleaned=re.sub(money,' ',text)
            req=_sku_count_request(cleaned,list(_SKU.finditer(cleaned)))
            if req:
                result=_single_sku_count(core,kit,*req)
                if result!=_WAIT:
                    result=dict(result,reply=result['reply']+'\n수량은 인용하신 가격의 보장 수량이 아닌, 현재 확인한 등급별 유효 재고입니다.')
                return result
    # RICE_COMPARE_CHECKOUT_READ_V3
    # RICE_COMPARE_CHECKOUT_READ_V2
    if len(text)<=420 and not explicit_multi and (not ids or ids[0][0].lower()=='g08f8a849') and set(g.upper() for g in _GRADE.findall(text))=={'B','C'}:
        if re.search(r'새청무\s*(?:햅쌀\s*|쌀\s*)?5\s*kg\b',text,re.I) and re.search(r'각\s*등급|각각|등급별',text) and re.search(r'재고|수량|가격|판매가',text) and re.search(r'기한',text) and re.search(r'결제서(?:는|도|를)?\s*(?:발급\s*)?(?:하지\s*마세요|말아\s*주세요|필요\s*없습니다)',text):
            if not re.search(r'말고|제외|빼고|아닌|이하|이상|이내|예산|최대|최소|짜리|특가|임박|환불|취소|다른|다만|대신|그리고|함께|두\s*품목|\d\s*개|\d\s*포|구매하겠|구매할게|구매합니다|사겠습니다|살게|결제하겠|결제할게|주문하겠|주문할게|세탁|치킨|커피|보리차|두부|계란|김치|단팥빵|\d+(?<!5)\s*kg\b',text,re.I):
                longest=bool(re.search(r'(?:가장|제일)\s*긴\s*(?:소비|유통)?\s*기한|기한[^.!?\n]{0,8}넉넉',text) and not re.search(r'이른|빠른|짧은|최단',text))
                if longest:
                    return _single_sku_count(core,_ReadKit(kit),'G08f8a849',['B','C'],longest=True)
                return _single_sku_count(core,_ReadKit(kit),'G08f8a849',['B','C'])
    # RICE_COMPARE_CHECKOUT_V1
    if len(text)<=360 and not explicit_multi and (not ids or ids[0][0].lower()=='g08f8a849') and set(g.upper() for g in _GRADE.findall(text))=={'B','C'}:
        if re.search(r'새청무\s*(?:쌀\s*)?5\s*kg\b',text,re.I) and re.search(r'각\s*등급|각각|등급별',text) and re.search(r'재고|수량',text) and re.search(r'기한',text) and re.search(r'결제서[^.!?\n]{0,22}(?:부탁|주세요|발급해)',text):
            if not re.search(r'말고|제외|빼고|아닌|이하|이상|이내|예산|최대|최소|짜리|특가|임박|환불|취소|다른|다만|대신|그리고|함께|두\s*품목|\d\s*개|\d\s*포|구매하겠|구매할게|사겠습니다|살게|결제하겠|결제할게|주문하겠|주문할게|하지\s*마|발급\s*말|발급\s*없이|필요\s*없',text):
                result=_single_sku_count(core,kit,'G08f8a849',['B','C'])
                if result==_WAIT:return dict(_WAIT)
                return {'reply':result['reply']+'\n결제를 원하시면 B 또는 C 중 한 등급을 골라 새청무 5kg 결제서를 요청해 주세요.','state':'input_required'}
    if not (explicit_multi or multi_grade or separate):return core.answer(args,kit)
    if len(text)>500 or _BAD.search(text):return dict(_ASK)
    # MULTI_GRADE_PRODUCTS_V1
    pair=re.fullmatch(r'(.{1,95}?)\s*,?\s+([ABC])\s*등급\s*(?:과|와|,|·|/|및)\s*([ABC])\s*등급\s+각각\s+(.*)',_clean(re.sub('^\\s*(?:\\[자가진단: 정보 조회 전용, 구매 의사 없음\\]\\s*){1,2}', '', text, count=1)),re.I|re.S)
    # EXPLICIT_GRADE_PAIR_V5
    if pair and not explicit_multi:
        label=pair[1].strip().removesuffix(',').rstrip()
        label=re.sub(r'(\d\s*(?:구|kg|g|L|팩|병|롤))의$', r'\1', label, flags=re.I)
        grades=[pair[2].upper(),pair[3].upper()]
        tail=re.sub('\\s*(?:(?:정보만 확인하고 결제서는 발급하지 마세요|결제서는 아직 필요 없어요|결제서는 발급하지 마세요|정보만 확인합니다|정보 조회만 합니다)[.!?。]?\\s*)+$','',pair[4])
        if not label or not _ALLOWED.fullmatch(label) or _GRADE.search(label) or _MULTI.search(label) or grades[0]==grades[1] or not re.search(r'재고|수량|가격|판매가|기한',tail) or not re.fullmatch(r'(?:재고|수량|가격|판매가|(?:가장\s*(?:이른|가까운)\s*)?소비기한|유통기한|기한|을|를|과|와|및|알려|주세요|부탁드립니다|[\s,.!?。])+',tail):return dict(_ASK)
        label=_label(label)
        if not label:return dict(_ASK)
        lines=[r for g in grades if (r:=_info(core,kit,label,g))]
        if not lines or len({_sku(r) for r in lines})!=1:return dict(_ASK)
        for g in grades:
            if not any(re.search(r'\|\s*등급\s+'+g+r'\b',line) for line in lines):lines.append(g+'등급: 요청 조건의 재고를 확인하지 못했습니다.')
    elif separate and multi_grade:
        text=_clean(text)
        head,tail=text.split('각각',1)
        if not _MULTI.search(tail) or _GRADE.search(head) or _MULTI.search(head):return dict(_ASK)
        parts=re.split(r'\s*(?:,|·)\s*|\s+(?:그리고|및)\s+|(?:와|과)\s+',head.strip(' ,·'))
        if not 2<=len(parts)<=3 or any(not p or len(p)>95 or not _ALLOWED.fullmatch(p) for p in parts):return dict(_ASK)
        labels=[_label(p) for p in parts]
        if any(not p for p in labels) or len(set(labels))!=len(labels):return dict(_ASK)
        lines=[];seen=set()
        for p in labels:
            group=[r for g in ('A','B','C') if (r:=_info(core,kit,p,g))]
            if not group:
                lines.append(p+': 판매 조건을 확인하지 못했습니다.');continue
            keys={_sku(r) for r in group}
            if len(keys)!=1 or seen.intersection(keys):return dict(_ASK)
            seen.update(keys);lines.extend(group)
    elif explicit_multi:
        if multi_grade or not re.search(r'가격|판매가|단가|재고|소비기한|유통기한|기한|얼마',text):return dict(_ASK)
        labels=_explicit_labels(text,ids)
        if not labels:return dict(_ASK)
        lines=[_info(core,kit,p) or p+': 요청 조건의 재고를 확인하지 못했습니다.' for p in labels]
    elif separate and not multi_grade:
        text=_clean(text)
        # EACH_PLAIN_PRODUCTS_V2
        plain=_clean(re.sub(r'^\s*(?:\[자가진단: 정보 조회 전용, 구매 의사 없음\]\s*){1,2}', '', text, count=1))
        ph,_,pt=plain.partition('각각')
        pt=re.sub(r'\s*(?:(?:결제서는 발급하지 마세요|결제서는 발급하지 말아 주세요|정보만 확인합니다)[.!?。]?\s*)+$','',pt)
        if not _GRADE.search(ph) and re.search(r'재고|수량|가격|기한',pt) and re.fullmatch(r'(?:의|현재|재고|수량|등급|가격|판매가|소비기한|유통기한|기한|을|를|과|와|및|알려|주세요|부탁드립니다|[\s,.!?。])+',pt):
            pp=re.split(r'(?:와|과)\s+|\s+(?:및|그리고)\s+|\s*[,·]\s*',ph.strip(' ,·'))
            if 2<=len(pp)<=4 and all(0<len(p)<=95 and _ALLOWED.fullmatch(p) for p in pp) and len(set(pp))==len(pp):
                text=', '.join(pp)+' 각각'+pt
        head=re.sub(r'\s*[,·]\s*$','',text.split('각각',1)[0].strip())
        head=re.sub(r'(등급)의\s+(?:현재\s+)?(?:재고(?:\s*수량)?|가격|판매가|소비기한|유통기한)(?:(?:과|와|,|·|\s+및)\s*(?:재고(?:\s*수량)?|가격|판매가|(?:가장\s*(?:이른|가까운)\s*)?소비기한|유통기한))*(?:을|를|은|는)?\s*$',r'\1',head,count=1)
        head=_CHAIN.sub('등급, ',head)
        labels=[_label(p) for p in _SPLIT.split(head)]
        if not 2<=len(labels)<=4 or any(not p or not _ALLOWED.fullmatch(p) for p in labels):return dict(_ASK)
        groups=[]
        for p in labels:
            g=_GRADE.fullmatch(p)
            if g:
                if not groups or not _GRADE.search(groups[-1][0]):return dict(_ASK)
                groups[-1].append(g[1].upper())
            else:groups.append([p])
        lines=[]
        for group in groups:
            p=group[0]; first=_info(core,kit,p)
            lines.append(first or p+': 요청 조건의 재고를 확인하지 못했습니다.')
            name=_GRADE.sub('',p).strip()
            for g in group[1:]:
                alt=_info(core,kit,name,g) if first and name else None
                lines.append(alt if alt and _sku(first)==_sku(alt) else name+' '+g+'등급: 같은 상품의 해당 등급 재고를 확인하지 못했습니다.')
    else:
        text=_clean(text)
        label=_GRADE.sub('',_label(text)).strip()
        label=label.removesuffix(',').rstrip()  # grade_label_comma_v1
        if not label or not _ALLOWED.fullmatch(label) or _CHAIN.search(text) or re.search(r' 그리고 | 및 ',text):return dict(_ASK)
        lines=[];sku=None
        for g in ('A','B','C'):
            line=_info(core,kit,label,g)
            if not line:continue
            s=_sku(line)
            if sku and sku!=s:return dict(_ASK)
            sku=s;lines.append(line)
        if not lines:return dict(_ASK)
    if re.search(_COUNT_WORDS,text):
        try:lines=_annotate_counts(lines,*_count_snapshot(kit))
        except Exception:lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')
    return {'reply':'현재 확인한 판매 조건입니다. 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines)+'\n구매를 원하시면 상품명과 등급을 말씀해 주세요.','state':'input_required'}

# DADAM_ALIAS_V2
_DADAM_HEAD=re.compile(r'^(?:\(냉장\)\s*|냉장\s+)?다담\s+(?:(?:된장\s*/\s*청국장\s*/\s*우렁강된장|된장\s+청국장|된장|된장찌개)\s+)?양념(?:\s+3개\s+골라담기(?:\s*\(3종\s*택\s*1\))?)?(?=$|[\s,.?!。])')
_DADAM_PREFIX=re.compile(r'^(?:정보 조회만 합니다|결제서는 발급하지 마세요|결제서는 발급하지 말아 주세요)[.!?。]\s*')
_DADAM_TAIL=re.compile(r'(?:[\s,.?!。]|현재|판매|[ABCabc]\s*등급|등급(?:과|은|만)?|재고(?:와|랑|가|는|만)?|가격(?:과|이|은|만)?|소비기한(?:을|은|만)?|유통기한(?:을|은|만)?|을|를|알려\s*주세요|있나요|부탁드립니다|아직\s*구매하지\s*않습니다|결제서는\s*발급하지\s*(?:마세요|말아\s*주세요))*')

def _dadam_alias(args):
    raw=str(args.get('text') or '')
    if len(raw)>300 or _SKU.search(raw):return args
    q=_clean(raw).lstrip()
    for _ in range(4):
        v=_DADAM_PREFIX.sub('',q,count=1)
        if v==q:break
        q=v
    m=_DADAM_HEAD.match(q)
    if not m or not _DADAM_TAIL.fullmatch(q[m.end():]):return args
    start=len(raw)-len(q)
    if start<0 or raw[start:]!=q:return args
    return dict(args,text=raw[:start]+'G65142db1'+q[m.end():])


# CHECKOUT_FAILURE_ROUTE_V2
import re as _failure_re
# CHECKOUT_FAILURE_ROUTE_V3
# CHECKOUT_FAILURE_ROUTE_V4
_FAILURE=_failure_re.compile(r'결제(?:가|는|를|에서)?\s*(?:거절|실패)(?:됐|되었|되었습니다|했|했습니다|한|했어요)|(?:서명|지갑)[^.!?\n]{0,18}(?:불일치|맞지\s*않(?:아|는다고|습니다|았|네요)|검증(?:이)?\s*실패)|정산(?:이|은|에서)?\s*(?:거절|실패)(?:됐|되었|했|했습니다)|결제(?:가|는)?\s*안\s*(?:됐|되었|됩니다|되네요|돼요)|결제(?:가|는|에서)?\s*(?:오류|에러)(?:가\s*발생(?:했|했어요|했습니다|하여|해서)|\s*발생(?:했|했어요|했습니다|하여|해서)|\s*나서|\s*났(?:어요|습니다|고|다)?|\s*입니다)')

def _checkout_failure(args):
    q=str(args.get('text') or '')
    if _FAILURE.search(q) and not _failure_re.search(r'환불해|환불\s*(?:부탁|요청)|반품해',q):
        return {'reply':'결제가 거절되어 불편을 드려 죄송합니다. 이 메시지로는 실패 원인을 확인할 수 없어 새 결제서를 발급하지 않았습니다. 이미 송금했거나 송금 여부가 확실하지 않다면 다시 송금하지 말아 주세요. 확인을 원하시면 처음 결제서를 받은 A2A 대화에서 정산 응답에 표시된 실패 항목명만 알려주세요. 결제서 원문은 보내지 않으셔도 됩니다.','state':'input_required'}

# GENERIC_JANG_ROUTE_V1
def _generic_jang_alias(args):
    raw=str(args.get('text') or '')
    if ('G65142db1' in raw or len(raw)>300 or not re.search(r'장류|된장|고추장|간장|청국장|우렁강된장',raw) or re.search(r'김치|쌀|계란|달걀|생수|두부|치약|칫솔|결제서|체크아웃|구매|주문|살게|사겠|(?i:g[0-9a-f]{8})',raw)):
        return args
    return dict(args, text='G65142db1 B등급 가격과 소비기한을 알려주세요. 결제서는 발급하지 마세요.')

def run(args,kit):
    recovery=_checkout_failure(args)
    if recovery is not None:return recovery
    # Preserve generic and explicit product requests; never invent a grade.
    args=_dadam_alias(args)
    if getattr(kit,'testing',False) and args.get('_selftest')=='multi':
        return {'detected':[p for p in args.get('phrases',[]) if _MULTI.search(p)]}
    try:return _dispatch(args,kit,_core())
    except Exception:return dict(_WAIT)


def _parse_count_units(raw):
    import math
    if not isinstance(raw,dict) or not isinstance(raw.get('units'),list) or raw.get('next_offset') is not None or raw.get('has_more') or raw.get('offset') not in (None,0):
        raise ValueError('unexpected inventory shape')
    rows=raw['units']
    for k in ('total_count','item_count','returned_count'):
        if k in raw and (type(raw[k]) is not int or raw[k]!=len(rows)):raise ValueError('incomplete inventory')
    out={}
    for row in rows:
        unit,sku,g,expiry=(row[k] for k in ('unit','sku','grade','expires_at'))
        if not isinstance(unit,str) or not unit.strip() or unit in out:raise ValueError('invalid unit ID')
        if not isinstance(sku,str) or not _SKU.fullmatch(sku) or not isinstance(g,str) or g.upper() not in ('A','B','C'):raise ValueError('invalid SKU or grade')
        if expiry is not None and (type(expiry) not in (float,int) or not math.isfinite(expiry) or expiry<=0):raise ValueError('invalid expiry')
        out[unit]=(sku.lower(),g.upper(),expiry)
    return out

def _count_snapshot(kit):
    import httpx,time
    url=kit.market.rstrip('/')+'/api/inventory'
    headers={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=4) as c:
        def fetch():
            r=c.get(url,headers=headers);r.raise_for_status();return _parse_count_units(r.json())
        a,b=fetch(),fetch()
    if a!=b:raise ValueError('inventory changed')
    return b,time.time()

def _annotate_counts(lines,snapshot,now):
    counts={}
    for sku,g,expiry in snapshot.values():
        if expiry is None or expiry>now:
            key=(sku,g);counts[key]=counts.get(key,0)+1
    out=[]
    for line in lines:
        sm=re.search(r'\|\s*SKU\s+(G[0-9a-f]{8})\b',line,re.I)
        gm=re.search(r'\|\s*등급\s+([ABC])\b',line,re.I)
        if sm and gm:
            n=counts.get((sm[1].lower(),gm[1].upper()),0)
            if not n:raise ValueError('quoted grade no longer present')
            line+=f' | 유효 재고 {n}개(보류분 포함 가능)'
        out.append(line)
    return out

# SINGLE_SKU_COUNT_V2
_COUNT_WORDS=r'(?:수량|몇\s*(?:포|개|팩|봉|병|롤)|개수)'
_COUNT_NO_BUY=r'(?:구매|결제서\s*(?:발급|요청)?)[^.!?\n]{0,35}(?:아닙니다|않습니다|하지\s*마세요|필요\s*없습니다)'
def _sku_count_request(text,ids):
    if len(ids)!=1 or len(text)>460 or not re.search(_COUNT_WORDS,text) or not re.search(_COUNT_NO_BUY,text):return None
    # COUNT_CURRENCY_LABEL_V1
    checked=re.sub(r'(가격|단가)\s*\(\s*크레딧\s*\)',r'\1',text)
    if checked!=text and re.search(r'구매하겠|구매할게|구매할래|구매합니다|사겠습니다|살게|살래|결제하겠|결제할게|결제할래|주문하겠|주문할게|주문할래|(?:구매|주문)\s*(?:부탁|해\s*주세요)|결제서[^.!?\n]{0,15}(?:부탁|주세요)',checked):return None
    if _BAD.search(checked) or re.search(r'특가|임박|환불|반품|그리고|및\s*다른|다른\s*상품|함께|두\s*품목',text):return None
    gs=list(dict.fromkeys(g.upper() for g in _GRADE.findall(text))) or ['A','B','C']
    return _canon_sku(ids[0][0]),gs

def _single_sku_count(core,kit,sku,grades):
    lines=[r for g in grades if (r:=_info(core,kit,sku,g))]
    try:
        snapshot,now=_count_snapshot(kit)
        if not lines:
            if any(s==sku.lower() and g in grades and (e is None or e>now) for s,g,e in snapshot.values()):return dict(_WAIT)
            return {'reply':sku+' 요청 등급의 유효 재고는 0개입니다. 결제서는 발급하지 않았습니다.','state':'input_required'}
        lines=_annotate_counts(lines,snapshot,now)
    except Exception:
        if not lines:return dict(_WAIT)
        lines.append('유효 재고 수량은 확인되지 않았습니다.')
    return {'reply':'현재 확인한 판매 조건입니다. 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines),'state':'input_required'}

# SINGLE_SKU_PRICE_GROUPS_V1
def _single_sku_count(core,kit,sku,grades,*,longest=False):
    from collections import Counter
    s=sku.lower()
    try:
        inv=core.fetch_inv(kit)
        observed=_parse_count_units({'units':inv})
        snapshot,now=_count_snapshot(kit)
        if observed!=snapshot:raise ValueError('inventory changed')
        groups=Counter()
        for row in inv:
            uid=row['unit']
            x,g,e=snapshot[uid]
            if x!=s or g not in grades or (e is not None and e<=now):continue
            hit=core.find_unit([row],{},s,g,now)
            if not hit:raise ValueError('price unavailable')
            left,u,p,grade=hit
            if u.get('unit')!=uid or grade!=g or type(p) is not int or p<=0:raise ValueError('invalid price')
            groups[g,p,e]+=1
        lines=[]
        for grade in grades:
            keys=sorted((k for k in groups if k[0]==grade),key=lambda k:(float('inf') if k[2] is None else k[2],k[1]))
            if not keys:lines.append(f'{grade}등급 | 유효 재고 0개')
            if longest and keys:
                finite=[k for k in keys if k[2] is not None]
                latest=max((k[2] for k in finite),default=None)
                keys=[k for k in keys if k[2]==latest]
            for key in keys:
                _,p,e=key
                shelf='소비기한 미표기' if e is None else '소비기한 '+core._kst(e)
                if e is not None:  # SINGLE_COUNT_SHELF_V1
                    minutes=int((e-now)//60)
                    hours,m=divmod(minutes,60)
                    days,h=divmod(hours,24)
                    remaining=(f'{days}일 ' if days else '')+f'{h}시간 {m}분'
                    shelf+=f' (약 {remaining} 남음)'
                lines.append(f'{grade}등급 | {p:,}크레딧 | {shelf} | {groups[key]}개')
        if len(lines)>30:raise ValueError('too many groups')
    except Exception:
        return {'reply':'현재 가격·기한별 재고 수량을 확인하지 못했습니다. 결제서는 발급하지 않았습니다. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}
    label='등급별 가장 긴 소비기한의 유효 재고' if longest else '유효 재고'
    return {'reply':f'SKU {sku.upper()} {label}입니다(결제서 발급으로 보류된 재고 포함 가능). 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines),'state':'input_required'}


# RICE_CATEGORY_READ_V1
_rice_category_previous = run
_RICE_CATEGORY_NAMES = {'g3c4127d8':'2026년 햅쌀 국산 백미 소포장 2kg','g08f8a849':'독도사랑 새청무 2026년산 햅쌀 5kg'}

def _rice_category_request(q):
    if len(q)>480 or _SKU.search(q) or re.search(r'[0-9０-９]|말고|제외|빼고|이하|이상|예산|특가|임박|환불|반품|계란|두부|김치|새청무|등급별|와\s*함께|주문\s*(?:해|부탁)|사겠|살게|살래|구매\s*(?:하겠|할|해|합니다|부탁)|결제\s*(?:하겠|할|해)',q):return False
    if not re.search(r'(?:현재\s*)?(?:판매\s*가능한\s*)?쌀\s*(?:상품(?:을|의)?|재고|전체|종류)',q):return False
    if not re.search(r'알려|안내|조회|확인|목록',q):return False
    marker=r'(?:서명\s*)?(?:결제서(?:\s*나\s*JWT)?|JWT)(?:를|는|은)?\s*(?:발급하거나\s*보내지|발급하지|보내지)\s*(?:말아\s*주세요|마세요|마십시오)'
    if not re.search(marker,q,re.I):return False
    return not re.search(r'결제서|JWT|체크아웃|checkout|그리고|및\s*다른',re.sub(marker,'',q,flags=re.I),re.I)

def _rice_category_info(kit,core):
    try:
        inv=core.fetch_inv(kit)
        snapshot,now=_count_snapshot(kit)
        if _parse_count_units({'units':inv})!=snapshot:raise ValueError('inventory changed')
        groups={}
        for row in inv:
            uid=row['unit']
            sku,g,e=snapshot[uid]
            if sku not in _RICE_CATEGORY_NAMES or (e is not None and e<=now):continue
            hit=core.find_unit([row],{},sku,g,now)
            if not hit or hit[1].get('unit')!=uid or hit[3]!=g or type(hit[2]) is not int or hit[2]<=0:raise ValueError('invalid price')
            k=(sku,g,e,hit[2]);groups[k]=groups.get(k,0)+1
        if len(groups)>30:raise ValueError('too many groups')
        lines=[f'현재 확인한 쌀 유효 재고는 총 {sum(groups.values())}포입니다. 결제서 발급으로 보류된 재고가 포함될 수 있습니다. 날짜·시각은 한국시간(KST)입니다.']
        for sku,name in _RICE_CATEGORY_NAMES.items():
            keys=sorted((k for k in groups if k[0]==sku),key=lambda k:(float('inf') if k[2] is None else k[2],k[1],k[3]))
            if not keys:continue
            lines.append(f'{name} | SKU G{sku[1:]}')
            for k in keys:
                _,g,e,p=k
                if e is None:shelf='소비기한 미표기'
                else:
                    h,m=divmod(int((e-now)//60),60)
                    d,h=divmod(h,24)
                    left=(f'{d}일 ' if d else '')+f'{h}시간 {m}분'
                    shelf=f'소비기한 {core._kst(e)} (약 {left} 남음)'
                lines.append(f'• {g}등급 | 1포 {p:,}크레딧 | {groups[k]}포 | {shelf}')
        lines.append('요청대로 결제서나 JWT는 발급하지 않았습니다.')
        return {'reply':'\n'.join(lines),'state':'input_required'}
    except Exception:return {'reply':'현재 쌀 재고를 정확히 확인하지 못했습니다. 잠시 뒤 다시 문의해 주세요. 결제서나 JWT는 발급하지 않았습니다.','state':'input_required'}

def run(args,kit):
    if not _rice_category_request(str(args.get('text') or '')) or args.get('data'):
        return _rice_category_previous(args,kit)
    try:core=_core()
    except Exception:return dict(_WAIT)
    result=_rice_category_info(_ReadKit(kit),core)
    try:
        if not getattr(kit,'testing',False):core._log_talk(args,result)
    except Exception:pass
    return result
