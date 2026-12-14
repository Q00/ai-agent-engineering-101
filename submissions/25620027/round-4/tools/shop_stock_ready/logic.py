import fcntl,json,re,runpy,time
from pathlib import Path

NAMES={
 '채소':(('쌈채소','쌈채소'),('시금치','시금치'),('취나물','취나물'),('콩나물','콩나물'),('부추','부추')),
 '생선':(('가자미','가자미'),('고등어','고등어')),
 '빵':(('치아바타','치아바타'),),
 '요거트':(('후디스 고단백','후디스.*고단백'),('그릭요거트','그릭요거트'),('플레인','플레인')),
}
MIN_B=re.compile(r'B\s*등급\s*이상',re.I)
TOFU_RULE=re.compile(r'두부(?:는|은|의)?[^.?!\n]{0,50}(?:제외|안\s*삽|안\s*사|사지\s*않|이상|미만)')
USES_TIME=re.compile(r'\d+\s*(?:시간|일)\s*(?:이상|이내|안에|후|뒤)|(?:오늘|내일|모레)\s*(?:저녁|아침|점심)|(?:모레|주말).{0,8}(?:먹|요리|쓸)')

def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def prune(root,now):
    path=root/'checkout-reservations.json'
    with (root/'checkout-reservations.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        prior=read(path,{})
        if not isinstance(prior,dict):return {}
        fresh={u:v for u,v in prior.items() if isinstance(v,dict) and
               type(v.get('until')) in (int,float) and v['until']>now and v.get('task')}
        if prior!=fresh:
            part=path.with_suffix('.expired')
            part.write_text(json.dumps(fresh,ensure_ascii=False)+'\n')
            part.replace(path)
        return fresh

def names(text,label):
    found=[(token,pattern) for token,pattern in NAMES.get(label,()) if token in text]
    return found[:1] if label=='요거트' else found

def local_grade(text,row):
    name=row.get('name') or ''
    for aliases in NAMES.values():
        for term,actual in aliases:
            if not re.search(actual,name):continue
            sub=re.search(re.escape(term)+r'[^.?!,·]{0,29}?\b([ABC])\s*등급\b(?!\s*이상)',text,re.I)
            if sub and not any(other in sub[0][len(term):] for other,_ in aliases):return sub[1].upper()
    return None

def phase(row,text,holds,task,now):
    expires=row.get('expires_at')
    if row.get('status','stock')!='stock' or row.get('grade') not in ('A','B','C') or expires and expires<=now:
        return 'stockout'
    condition=local_grade(text,row)
    tofu='두부' in (row.get('name') or '') and TOFU_RULE.search(text)
    if (row.get('kind')=='food' and expires and expires-now<=1800 or condition and row['grade']!=condition or MIN_B.search(text) and row['grade']=='C' or
            tofu and (row['grade']=='C' and 'C등급' in tofu[0] or
                      '하루 미만' in tofu[0] and expires and expires<now+86400)):
        return 'conditions'
    entry=holds.get(row['unit'],{})
    if entry.get('until',0)>now and entry.get('task')!=task:return 'reserved'
    return 'ready'

def acknowledged(text,label):
    return bool(re.search(re.escape(label)+r'(?:은|는)?\s*(?:알겠습니다|됐습니다|괜찮습니다|필요\s*없|말고|제외)',text))

def selection(original,base,parsed,units,items,pick,matches,text,size,holds,task,now):
    done={p['label'] for p in parsed['items'] if acknowledged(text,p['label'])}
    parsed['items']=[p for p in parsed['items'] if p['label'] not in done]
    found,missing,unknown=original(base,parsed,units,items,pick,matches,text,size)
    explicit={sku.casefold() for sku in parsed['skus']}
    explicit.update(x.casefold() for x in re.findall(r'(?<![A-Za-z0-9_])G[0-9a-fA-F]{8}(?![A-Za-z0-9_])',text))
    if explicit:
        named={u['sku'] for u in units if u['sku'].casefold() in explicit}
        if named:
            for sku in named:found.setdefault(sku,{'label':items.get(sku,{}).get('name',sku)})
            for wanted in parsed['items']:
                if any(matches(items.get(sku,{}),wanted) for sku in named):missing.pop(wanted['label'],None)
    for label in done:
        missing.pop(label,None)
        found={sku:meta for sku,meta in found.items() if meta.get('label')!=label or sku.casefold() in explicit}
    for wanted in parsed['items']:
        if wanted['label'] not in NAMES:continue
        choices=names(text,wanted['label'])
        related=[u for u in units if matches(u,wanted)]
        if not related:continue
        ids={u['sku'] for u in related}
        if any(s.casefold() in explicit for s in ids):continue
        leafy=(wanted['label']=='채소' and re.search(r'신선\s*(?:채소|야채)|나물|쌈',text))
        leafy_names=r'쌈채소|시금치|취나물|콩나물|부추'
        if not choices and any(u['sku'] in found and u['grade'] in ('A','B') and
                               (not leafy or re.search(leafy_names,u.get('name') or '')) and
                               phase(u,text,holds,task,now)=='ready' for u in related):
            continue
        best={}
        for word,pattern in (choices or [(wanted['label'],None)]):
            scoped=[u for u in related if pattern is None or re.search(pattern,u.get('name') or '')]
            live=[u for u in scoped if phase(u,text,holds,task,now)=='ready']
            if leafy and not choices:
                fresh=[u for u in live if re.search(leafy_names,u.get('name') or '')]
                live=fresh or live
            preferred=[u for u in live if u['grade'] in ('A','B')] if not choices else []
            candidate=pick(preferred or live,wanted,parsed['household'])
            if candidate:best[candidate['sku']]=wanted
        if best:
            found={**{sku:meta for sku,meta in found.items() if sku not in ids},**best}
            missing.pop(wanted['label'],None)
        elif choices:
            named=[u for u in related if any(re.search(pattern,u.get('name') or '') for _,pattern in choices)]
            scoped=pick(named,wanted,parsed['household'])
            found={sku:meta for sku,meta in found.items() if sku not in ids}
            if scoped:
                found[scoped['sku']]=wanted
                missing.pop(wanted['label'],None)
            else:missing[wanted['label']]='/'.join(word for word,_ in choices)
    return found,missing,unknown

def compartment(request,units,text,holds,task,now):
    reasons=[phase(u,text,holds,task,now) for u in units]
    active=[u for u,reason in zip(units,reasons) if reason=='ready']
    if not units:return request,active,'stockout'
    if not active:
        if 'reserved' in reasons:return request,active,'reserved'
        wants_higher=request.get('grade') in ('A','B') or MIN_B.search(text)
        if wants_higher and any(u.get('grade')=='C' for u in units):
            return {**request,'text':text},units,'ready'
        return request,active,'conditions'
    args={**request,'text':text}
    named=any(names(text,k) for k in NAMES)
    if MIN_B.search(text) or named and (any(local_grade(text,u) for u in units) or TOFU_RULE.search(text)):
        args['grade']=None
    if named and not USES_TIME.search(text):
        args.pop('deadline',None)
        args.pop('need_hours',None)
    return args,active,'ready'

def availability(units,now,quote):
    buckets={}
    for row in units:
        q=quote(row)
        value=q.get('price')
        valid=(type(value) is int and q.get('grade_eligible',True) and
               q['floor']<=value<=row.get('list_price',0))
        key=(row['grade'],value if valid else None)
        count,exp=buckets.get(key,(0,None))
        end=row.get('expires_at')
        exp=(min(exp,end) if exp is not None else end) if end else exp
        buckets[key]=(count+1,exp)
    lines=[]
    for (grade,amount),(count,end) in sorted(buckets.items(),key=lambda x:(x[0][0],x[0][1] or 0)):
        suffix=''
        if end:
            rest=max(0,int(end-now))
            suffix=f' · 남은 기한 {rest//3600}시간 {rest//60%60}분'
        value=f'{amount:,}원' if amount else '판매가 조건 확인 중'
        lines.append(f'{grade}등급 {count}개 · {value}{suffix}')
    return lines

def diagnostic(units,reason):
    first=units[0]
    name=first.get('name') or first['sku']
    detail='다른 손님의 결제 보류가 끝나면 다시 확인해 주세요.' if reason=='reserved' else '요청하신 구매 조건을 충족하는 단위를 확인하지 못했습니다.'
    now=time.time()
    rows=[u for u in units if u['sku']==first['sku'] and phase(u,'',{},None,now)!='stockout']
    try:
        quote=runpy.run_path('tools/shop_quote/logic.py')
        book=read(Path('state/prices.json'),{})
        fees=quote['market_fees']({})
        opts={'now':now,'market_fee_bps':fees[0],'network_fee_credits':fees[1]}
        facts=availability(rows,now,lambda u:quote['price'](u,book,opts,None,True))
    except (OSError,ValueError,TypeError,KeyError):
        facts=availability(rows,now,lambda u:{})
    return {'lines':[f'{name} ({first["sku"]}): {detail}',*facts],
            'rows':[],'missing':[],'shortage':[],
            'data':{'inventory_check':{'sku':first['sku'],'reason':reason}}}


def run(args,kit):
    units=args.get('units') or []
    if not isinstance(units,list):return {'error':'units must be an array'}
    now=args.get('now')
    if type(now) not in (int,float):return {'error':'now is required'}
    return {'ready_units':sum(phase(u,str(args.get('text') or ''),{},None,now)=='ready'
                              for u in units if isinstance(u,dict) and u.get('unit'))}
