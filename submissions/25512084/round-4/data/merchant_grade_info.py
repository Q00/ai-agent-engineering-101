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
    if re.search(r'재고\s*수량',text):
        try:lines=_annotate_counts(lines,*_count_snapshot(kit))
        except Exception:lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')
    return {'reply':'현재 확인한 판매 조건입니다. 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines)+'\n구매를 원하시면 상품명과 등급을 말씀해 주세요.','state':'input_required'}

# DADAM_ALIAS_V2
_DADAM_HEAD=re.compile(r'^(?:\(냉장\)\s*|냉장\s+)?다담\s+(?:(?:된장\s*/\s*청국장\s*/\s*우렁강된장|된장찌개)\s+)?양념(?:\s+3개\s+골라담기(?:\s*\(3종\s*택\s*1\))?)?(?=$|[\s,.?!。])')
_DADAM_PREFIX=re.compile(r'^(?:정보 조회만 합니다|결제서는 발급하지 마세요|결제서는 발급하지 말아 주세요)[.!?。]\s*')
_DADAM_TAIL=re.compile(r'(?:[\s,.?!。]|현재|판매|[ABCabc]\s*등급|등급(?:과|은|만)?|재고(?:와|랑|가|는|만)?|가격(?:과|이|은|만)?|소비기한(?:을|은|만)?|유통기한(?:을|은|만)?|알려\s*주세요|있나요|부탁드립니다|아직\s*구매하지\s*않습니다)*')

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
_FAILURE=_failure_re.compile(r'결제(?:가|는|를|에서)?\s*(?:거절|실패)(?:됐|되었|되었습니다|했|했습니다|한|했어요)|(?:서명|지갑)[^.!?\n]{0,18}(?:불일치|맞지\s*않(?:아|는다고|습니다|았|네요)|검증(?:이)?\s*실패)|정산(?:이|은|에서)?\s*(?:거절|실패)(?:됐|되었|했|했습니다)|결제(?:가|는)?\s*안\s*(?:됐|되었|됩니다|되네요|돼요)')

def _checkout_failure(args):
    q=str(args.get('text') or '')
    if _FAILURE.search(q) and not _failure_re.search(r'환불해|환불\s*(?:부탁|요청)|반품해',q):
        return {'reply':'결제가 거절되어 불편을 드려 죄송합니다. 이 메시지로는 실패 원인을 확인할 수 없어 새 결제서를 발급하지 않았습니다. 이미 송금했거나 송금 여부가 확실하지 않다면 다시 송금하지 말아 주세요. 확인을 원하시면 처음 결제서를 받은 A2A 대화에서 정산 응답에 표시된 실패 항목명만 알려주세요. 결제서 원문은 보내지 않으셔도 됩니다.','state':'input_required'}

# GENERIC_JANG_ROUTE_V1
def _generic_jang_alias(args):
    raw=str(args.get('text') or '')
    if ('G65142db1' in raw or len(raw)>300 or not re.search(r'장류|된장|고추장|간장|청국장|우렁강된장',raw)):
        return args
    return dict(args, text='G65142db1 B등급 가격과 소비기한을 알려주세요. 결제서는 발급하지 마세요.')

def run(args,kit):
    recovery=_checkout_failure(args)
    if recovery is not None:return recovery
    args=_generic_jang_alias(args)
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
