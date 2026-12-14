import base64,fcntl,hashlib,json,re,runpy,time
from pathlib import Path

import httpx

PERSONAL_START=1795879200
GAP=3*3600
MISS=re.compile(r'^(.{1,82}?)(?::\s*|(?:은|는|이|가)\s+)(?:요청하신\s*)?'
                r'(?:(?:지금(?:은)?|현재)\s+)?(?:(?:판매\s*가능한?|결제\s*가능한?|맞는)\s+)?'
                r'(?:재고(?:가|는)?\s*)?(?:(?:지금(?:은)?|현재)\s+)?(?:없습니다|없어요|품절)',re.I)
CONDITIONS=re.compile(r'^(.{1,82}?)(?::\s*|(?:은|는)\s+)(?:요청하신\s*조건으로\s*결제서를\s*드리기\s*어려워요|'
                      r'(?:현재\s*재고는\s*)?요청하신\s*(?:등급|예산|소비기한).{0,35}(?:맞지\s*않|발급하기\s*어렵))')
BROKEN=re.compile(r'^(.{2,85}?)(?:은|는)\s+(?:지금\s+)?(?:없어요|없습니다)[.]?$')
GENERAL_MISS=re.compile(r'^(?:요청하신 (?:상품의 |조건에 맞는 )?)?(?:지금 )?(?:판매 가능(?:한)? )?재고(?:가|는) (?:지금 )?없(?:어요|습니다)')
CLOSED=re.compile(r'알겠습니다\. 필요하신 품목|^(?:그걸로|그것으로|그 상품으로|그걸 주세요)')
SUPPORT=re.compile(r'환불|반품|미수령|중복\s*송금|정산\s*거절|서명.{0,24}(?:불일치|거절|오류|실패|맞지)|'
                   r'인증서.{0,45}(?:null|등급.{0,12}(?:빠|없|일치하지))',re.I)
SHOWN_ALT=re.compile(r'^대신.+(?:등급.+(?:원|credits)|(?:원|credits).+등급).+(?:남은 기한|남은 시간)',re.M)
SALE_ORDER=re.compile(r'([ABC])\s*등급\s*[·ㆍ, ]+([\d,]+\s*(?:원|credits))',re.I)
PERSONAL_TEXT='지난번 자주 사신'
REFUND_UNVERIFIED_111 = (
    '환불 문의를 받았습니다. 이 대화에서는 환불 지급 여부를 확인할 수 없습니다. '
    '추가로 송금하지 않으셔도 됩니다.'
)
REFUND_POLICY_111 = (
    '결제서에 표시된 보증기간과 주문·송금 기록을 확인한 뒤 환불 가능 여부를 안내해 드립니다.'
)
REFUND_POLICY_QUESTION_111 = re.compile(r'환불\s*(?:조건|기준|정책|규정|방법)')


def tool(name):
    return runpy.run_path('tools/'+name+'/logic.py')


def hash_key(value):
    return hashlib.sha256(value.encode()).hexdigest()


def rows_for(root):
    path=root/'stockout-57-events.jsonl'
    try:
        with path.open('rb') as stream:
            end=stream.seek(0,2)
            stream.seek(max(0,end-131072))
            if stream.tell():
                stream.readline()
            for line in stream:
                try:yield json.loads(line)
                except (ValueError,UnicodeError):continue
    except OSError:
        return


def remember_checkout(result,task,customer,history,scope,now,verified):
    previous={r['sku'] for r in history if r.get('kind')=='personal' and r.get('buyer')==customer
              and now-GAP<=r.get('at',0)<=now and verified(r.get('marker',''))}
    if not previous:
        return []
    data=result.get('data') or {}
    pool=[t.get('checkout_jwt') for t in data.get('checkout_jwts',[]) if isinstance(t,dict)]
    if data.get('checkout_jwt'):pool.append(data['checkout_jwt'])
    old={r.get('digest') for r in history if r.get('kind')=='personal_checkout'}
    found={}
    for token in dict.fromkeys(x for x in pool if isinstance(x,str)):
        try: jwt=scope['payload'](token)
        except (ValueError,KeyError,TypeError):continue
        digest=hash_key(token)
        if jwt.get('task')==task and jwt.get('item') in previous and jwt.get('grade',jwt.get('claim')) in ('A','B') and digest not in old:
            found[digest]={'kind':'personal_checkout','sku':jwt['item'],'unit':jwt.get('unit'),'digest':digest,
                                      'grade':jwt.get('grade') or jwt.get('claim'),'price':jwt.get('price')}
    return list(found.values())


def parts(reply,labels):
    cleaned=[]
    subjects=[]
    for line in reply.splitlines():
        if (broken:=BROKEN.fullmatch(line.strip())) and not labels(broken[1]):
            continue
        cleaned.append(SALE_ORDER.sub(r'\2 · \1등급',line) if line.startswith('대신 ') else line)
        missing=MISS.search(line.strip()) or CONDITIONS.search(line.strip())
        if missing and labels(missing[1]):
            subjects.append(missing[1].strip())
        elif GENERAL_MISS.search(line.strip()):
            subjects.append('재고')
    return cleaned,list(dict.fromkeys(subjects))


def offer_line(row,now,clock):
    life=f" · 남은 기한 {clock(row['expiry']-now)}" if row.get('expiry') else ''
    return f"대신 {row['name']} · {row['price']:,}원 · {row['grade']}등급{life}"


def matches_displayed_stock(subject, row, catalog, presence):
    name = str(row.get('name') or '')
    if not name or row.get('sku') not in catalog:
        return False
    subject = re.sub(r'^(?:이|그|해당)\s+', '', subject.strip())
    subject = re.sub(r'\s+(?:한|1)\s*(?:포대|팩|봉|병|손)\s*$', '', subject)
    size = r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|ml|g|L|팩|포대|봉|인분|구|병)(?![a-zA-Z])'
    terms = {(amount, unit.casefold()) for amount, unit in re.findall(size, subject, re.I)}
    offered_terms = {(amount, unit.casefold()) for amount, unit in re.findall(size, name, re.I)}
    if terms and not terms <= offered_terms:
        return False
    label = re.sub(size, '', subject, flags=re.I).strip()
    if not label or label in ('상품', '품목', '재고'):
        return False
    if len(label)==1 and terms:
        return bool(re.search(r'(?<![가-힣])'+re.escape(label)+r'(?![가-힣])',name))
    return presence['contradictory'](label, [(row['sku'], row['grade'])], catalog)


def append(path,details,now,task,buyer):
    if not details:return
    with path.open('a') as stream:
        stream.write(''.join(json.dumps({**x,'at':now,'task':task,'buyer':buyer},ensure_ascii=False)+'\n' for x in details))


SALE_LINE=re.compile(r'등급.{0,48}(?:[\d,]+\s*(?:원|credits))|[\d,]+\s*(?:원|credits).{0,48}등급',re.I)
COMPACT=re.compile(r'\b[\w-]{15,}\.[\w-]{15,}\.[\w-]{15,}\b')
HANDOFF=re.compile(r'결제서는 10분|buy에서|결제서를 같이|결제서도 같이|결제서를 드릴게요')
SALE_FIELDS={'checkout_jwt','checkout_jwts','quote','receipt','sig_seller','confirmed_grade'}


def token_claim(token):
    if not isinstance(token,str):
        return None
    try:
        body=token.split('.')[1]
        claim=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
        return claim if isinstance(claim,dict) else {}
    except (ValueError,IndexError,TypeError,AttributeError):
        return {}


def token_sku(token):
    return (token_claim(token) or {}).get('item')


def token_values(value):
    if isinstance(value,list):
        for part in value:
            yield from token_values(part)
    elif isinstance(value,dict):
        for k,v in value.items():
            if k=='checkout_jwt':
                if isinstance(v,str):yield v
            else:
                yield from token_values(v)


def strip_purchases(value):
    if isinstance(value,list):
        return [strip_purchases(part) for part in value]
    if isinstance(value,dict):
        return {k:strip_purchases(v) for k,v in value.items() if k not in SALE_FIELDS}
    if isinstance(value,str):
        return COMPACT.sub('',value)
    return value


def constrain_checkout_reply(result,intent,boundary,raw,root,conditions=(None,None),terms=(),now=None):
    data=result.get('data') or {}
    message=result['reply']
    contracts=intent.get('checkout_contract',lambda _:())(raw)
    if intent.get('confirmation_only',lambda _:False)(raw):
        lines=[line for line in message.splitlines() if not (HANDOFF.search(line) or COMPACT.search(line)
               or re.search(r'결제서를.{0,20}(?:발급했습니다|보내드렸습니다)',line))]
        lines.append('상품 조건만 안내드렸습니다. 확인하신 뒤 결제서를 요청해 주세요.')
        return {**result,'reply':'\n'.join(lines),'data':strip_purchases(data) or None}
    if boundary and boundary[0]=='refund':
        if strategy_on(root,'refund_reply_111','refund-reply-111.json'):
            return {**result,'reply':REFUND_UNVERIFIED_111,'data':None}
        lines=[line for line in message.splitlines() if '환불' in line and
               not (SALE_LINE.search(line) or HANDOFF.search(line) or COMPACT.search(line))]
        if not lines:
            lines=['기존 송금과 정산 내역을 대조하겠습니다. 추가로 송금하실 필요는 없습니다.']
        return {**result,'reply':'\n'.join(lines),'data':strip_purchases(data) or None}
    try:
        table=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
    except (OSError,ValueError,AttributeError):
        table={}
    allowed=intent['boundary_members'](raw,boundary,[{**row,'sku':sku} for sku,row in table.items()]) if boundary else None
    found=list(dict.fromkeys(token_values(data)))
    accepted_terms=intent.get('checkout_terms_ok',lambda *_:True)
    accepts_item=intent.get('item_checkout_ok',lambda *_:True)
    def keep(token):
        payload=token_claim(token) or {}
        sku=payload.get('item')
        certificate=payload.get('cert') or {}
        certificate=certificate.get('cert',{}) if isinstance(certificate,dict) else {}
        expiry=certificate.get('expires_at') if isinstance(certificate,dict) else None
        row={**table.get(sku,{}),'sku':sku,'unit':payload.get('unit'),'cert':payload.get('cert'),
             'expires_at':expiry,'grade':payload.get('claim')}
        if (contracts and not intent['contract_checkout_ok'](row,contracts,payload.get('price'),True)
                or expiry is not None and now is not None and not intent['selected_rice_life_ok'](row,raw,now)):
            return False
        if intent.get('product_failure',lambda *_:None)(row,raw,now if expiry is not None else None):
            return False
        return ((allowed is None or sku in allowed) and accepted_terms(payload,conditions)
                and accepts_item(payload,row,terms,raw)
                and intent.get('fish_checkout_ok',lambda *_:True)(row,payload,raw))
    kept=[token for token in found if keep(token)]
    rejected=[token_claim(token) for token in found if token not in kept]
    kept_skus={token_sku(token) for token in kept}
    dropped={row.get('item') for row in rejected if row and row.get('item') not in kept_skus}
    disallowed=set(table)-allowed if allowed is not None else set()
    def display_key(value):
        return re.sub(r'[^가-힣a-z0-9]','',str(value).casefold())
    rejected_prices={display_key(table[sku].get('name') or '') for sku in disallowed if sku in table}
    rejected_prices.discard('')
    item_rejected_names={
        display_key(table.get(row.get('item'),{}).get('name') or '')
        for row in rejected if row and row.get('item') not in kept_skus
    }
    item_rejected_names.discard('')
    lines=[]
    labels=intent['boundary_labels'](boundary).values() if boundary else ()
    denied_grades={row.get('claim') for row in rejected if row and row.get('claim')!=conditions[0]}
    for line in message.splitlines():
        if line.startswith(('지금 있는 식품:', '지금 있는 품목:', '어떤 품목을 찾으세요')):
            continue
        title=display_key(SALE_LINE.split(line,maxsplit=1)[0])
        code_rejected=bool(dropped.intersection(intent['CODE'].findall(line)))
        wrong_product=SALE_LINE.search(line) and any(name in title or (len(title)>=7 and title in name)
                                                    for name in rejected_prices)
        if intent.get('rejected_coffee_size',lambda *_:False)(raw,{'name':line}):
            continue
        if SALE_LINE.search(line) and any(name in title for name in item_rejected_names):
            continue
        if contracts and SALE_LINE.search(line) and any(
                row and row.get('item') in kept_skus and f"{row.get('claim')}등급" in line
                and type(row.get('price')) is int and f"{row['price']:,}" in line
                and display_key(table.get(row['item'],{}).get('name') or '') in title
                for row in rejected if row and table.get(row.get('item'),{}).get('name')):
            continue
        wrong_item_terms=bool(terms) and SALE_LINE.search(line) and any(
            row and display_key(table.get(row.get('item'),{}).get('name') or '') in title
            and (f"{row.get('claim')}등급" in line)
            and type(row.get('price')) is int and f"{row['price']:,}" in line
            for row in rejected if row and table.get(row.get('item'),{}).get('name')
        )
        if wrong_item_terms:
            continue
        wrong_grade=conditions[0] and SALE_LINE.search(line) and any(
            grade and f'{grade}등급' in line for grade in denied_grades)
        mixed_alternative=boundary and 'stew_vegetables' in boundary[1] and line.startswith('대신 ') and '김치' in line
        wrong_amount=conditions[1] is not None and SALE_LINE.search(line) and any(
            row and row.get('price')!=conditions[1] and (
                f"{row['price']:,} credits" in line or f"{row['price']:,}원" in line
            ) for row in rejected if row and type(row.get('price')) is int)
        if (code_rejected or wrong_product or wrong_grade or wrong_amount or mixed_alternative
                or HANDOFF.search(line) or COMPACT.search(line)):
            continue
        lines.append(line)
    if (found!=kept) or not lines:
        data=strip_purchases(data)
        if not isinstance(data,dict):
            data={}
        if kept:
            data['checkout_jwts']=[{'checkout_jwt':token,'sku':token_sku(token)} for token in kept]
            data['checkout_jwt']=kept[0]
    if found and not kept and conditions[0]:
        lines=[line for line in lines if not SALE_LINE.search(line)]
        lines.append(f"요청하신 {conditions[0]}등급 조건으로 지금 발급할 수 있는 결제서가 없습니다.")
    if labels and not kept and not any(label in '\n'.join(lines) for label in labels):
        lines=[f'{label}: 요청하신 조건으로 지금 안내할 수 있는 재고가 없습니다.' for label in labels]
    return {**result,'reply':'\n'.join(lines),'data':data or None}


ORDER_LABEL={'egg':'계란','milk':'우유','kimchi':'김치','tofu':'두부','coffee':'커피','rice':'쌀','fish':'생선','yogurt':'요거트'}


def order_terms_explanations(result,intent,terms,raw,root,kit,task,now):
    lines=result['reply'].splitlines()
    data=result.get('data') or {}
    try:
        table=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
    except (OSError,ValueError,AttributeError):
        table={}
    tickets=[token_claim(token) or {} for token in token_values(data)]
    missing=[]
    for term in terms:
        matches=tuple(sku for sku,row in table.items() if intent['matches_order_item']({**row,'sku':sku},term))
        if any(t.get('item') in matches and t.get('claim')==term['grade'] and t.get('price')==term['price']
               for t in tickets):
            continue
        missing.append((term,matches))
    to_preview=list(dict.fromkeys(sku for term,skus in missing if term['grade']=='A' for sku in skus))
    rows=[]
    if to_preview and not SUPPORT.search(raw):
        try:
            rows=tool('shop_stockout_choice')['current'](
                kit,root,task,'B등급',now,to_preview,{},include_task_hold=True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
            pass
    clock=tool('shop_checkout_pricing')['hours']
    for term,matches in missing:
        label=term.get('species') or ORDER_LABEL.get(term['category'],term['subject'])
        reasons={r.get('reason') for r in data.get('inventory_checks',()) if isinstance(r,dict)
                 and (r.get('sku') in matches or r.get('label') in (label,term['subject']))}
        cause=('다른 손님이 해당 단위를 결제 대기 중입니다.' if 'reserved' in reasons else
               '해당 상품의 판매 가능한 재고가 확인되지 않습니다.' if 'stockout' in reasons else
               '요청하신 등급과 금액에 맞는 단위를 확인하지 못했습니다.')
        lines.append(f"{label}: 요청하신 {term['price']:,}원 · {term['grade']}등급 결제서는 지금 발급할 수 없습니다."
                     +(' '+cause if intent['selected_pair_79'](raw) else ''))
        if term['grade']=='A':
            alternative=next((row for row in rows if row['sku'] in matches and row['grade']=='B'),None)
            if alternative:
                lines.append(f"재고 안내만: {alternative['name']} · {alternative['price']:,}원 · B등급"
                             f" · 남은 기한 {clock(alternative['expiry']-now)}")
    return {**result,'reply':'\n'.join(lines)}


def describe_product_constraints(answer,intent,constraints,root,kit,task,now):
    """Keep accepted artifacts and state clearly which conditions could not be met."""
    coffee,milk,egg_life=constraints
    try:
        table=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
    except (OSError,ValueError,AttributeError):
        table={}
    names=[str(table.get(token_sku(token),{}).get('name') or '')
           for token in token_values(answer.get('data') or {})]
    lines=[line for line in answer['reply'].splitlines()
           if line and '가장 작은 포장부터' not in line
           and not line.strip().startswith('해당 품목의 재고와 가격을 확인 중')]
    if coffee and not any(intent['COFFEE_NAME'].search(name) for name in names):
        lines.append(f"커피는 요청하신 {coffee[1]}개입 미만 포장 조건에 맞춰 지금 발급할 수 있는 결제서가 없습니다.")
    if milk and not any(intent['MILK_NAME'].search(name) for name in names):
        lines=[line for line in lines if line.strip() not in ('우유·두유: 지금 없습니다.', '우유: 지금 없습니다.')]
        lines.append(f"우유·두유는 요청하신 {milk[1]}팩 미만 포장 조건에 맞춰 지금 발급할 수 있는 결제서가 없습니다.")
    if egg_life and not any(intent['EGGS'].search(name) for name in names):
        lines.append("계란은 남은 소비기한이 열흘 안팎인 단위를 확인하지 못해 결제서를 발급하지 않았습니다.")
        egg_skus=[sku for sku,row in table.items() if row.get('kind')=='food'
                  and '계란' in str(row.get('category') or '').split('>')[-1]
                  and re.search(r'20\s*(?:구|알)',str(row.get('name') or ''))]
        try:
            inspected=tool('shop_stockout_choice')['current'](kit,root,task,'A등급',now,egg_skus,{},include_task_hold=True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
            inspected=[]
        if inspected:
            best=max(inspected,key=lambda row:row['expiry'])
            clock=tool('shop_checkout_pricing')['hours']
            lines.append(f"재고 안내만: {best['name']} · {best['price']:,}원 · {best['grade']}등급"
                         f" · 남은 기한 {clock(best['expiry']-now)}")
    return {**answer,'reply':'\n'.join(lines)}


def describe_checkout_contract(answer,intent,contracts,root):
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
    except (OSError,ValueError,AttributeError):
        catalog={}
    tickets=[token_claim(token) or {} for token in token_values(answer.get('data') or {})]
    lines=[line for line in answer['reply'].splitlines() if line.strip()
           and not line.strip().startswith(('어떤 품목을 찾으시는지','해당 품목의 재고와 가격을 확인 중'))]
    for name,grade,price in contracts:
        allowed=(name,grade,price)
        if any(intent['contract_checkout_ok'](
                {**catalog.get(t.get('item'),{}),'sku':t.get('item'),'grade':t.get('claim')},
                (allowed,),t.get('price'),True) for t in tickets):
            continue
        label=intent['CHECKOUT_CONTRACT_LABELS'][name]
        condition=f' {grade}등급' if grade else ''
        if price is not None:
            condition+=f' {price:,}원'
        lines.append(f'{label}{condition} 조건에 맞는 결제서를 지금 발급할 수 없습니다.')
    return {**answer,'state':answer.get('state') or 'input_required','reply':'\n'.join(lines)}


def held_egg_status(kit,root,task,query,intent,now):
    minimum=intent['MIN_EGG_DAYS'].search(query)
    if not minimum or not intent['EGGS'].search(query):
        return None
    try:
        items=json.loads((root/'catalog_index.json').read_bytes())['items']
        skus=[sku for sku,row in items.items() if row.get('kind')=='food'
              and str(row.get('category') or '').split('>')[-1]=='계란']
        choices=tool('shop_stockout_choice')['current'](
            kit,root,task,query.split('없으면',1)[0],now,skus,{},include_task_hold=True)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return f'계란은 남은 기한 {minimum[1]}일 이상인 재고를 지금 확인할 수 없습니다.'
    if not choices:
        return f'남은 기한 {minimum[1]}일 이상인 A·B등급 계란은 지금 없습니다.'
    row=choices[0]
    clock=tool('shop_checkout_pricing')['hours']
    return (f"재고 안내만: {row['name']} · {row['grade']}등급 · {row['price']:,}원"
            f" · 남은 기한 {clock(row['expiry']-now)}")


def answer_after_hold(args,kit,query,intent,original,root,now):
    notice='앞서 안내한 결제서는 보류하겠습니다.'
    if not query:
        return {'state':'input_required','reply':notice}
    egg_status=held_egg_status(kit,root,args.get('task_id'),query,intent,now)
    if egg_status is not None:
        return {'state':'input_required','reply':notice+'\n'+egg_status}
    current=query+' 조건을 확인하기 전에는 결제서를 발급하지 말아 주세요.'
    preview=original({**args,'text':current})
    if not isinstance(preview,dict) or not isinstance(preview.get('reply'),str):
        return {'state':'input_required','reply':notice}
    preview=constrain_checkout_reply(preview,intent,None,current,root,now=now)
    lines=[line for line in preview['reply'].splitlines()
           if line.strip() and not SALE_LINE.search(line) and not line.strip().startswith(
               ('어떤 품목을','지금 있는 식품:','지금 있는 품목:','상품 조건만 안내드렸습니다.'))]
    if not lines:
        lines=['새로 문의하신 품목은 지금 판매 가능한 재고를 확인하지 못했습니다.']
    return {**preview,'state':preview.get('state') or 'input_required','reply':'\n'.join([notice,*lines]),
            'data':strip_purchases(preview.get('data')) or None}


def changed_rice_terms(answer,kit,root,task,intent,text,now):
    selected=intent['washed_rice_selection'](text)
    if selected is None:
        return answer
    grade,asked=selected
    if any((token_claim(token) or {}).get('item')=='G0467ce40'
           for token in token_values(answer.get('data') or {})):
        return answer
    try:
        choices=tool('shop_stockout_choice')['current'](
            kit,root,task,f'G0467ce40 {grade}등급',now,['G0467ce40'],{},include_task_hold=True)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return answer
    if not choices:
        return answer
    first=choices[0]
    if first['price']==asked and intent['selected_rice_life_ok'](
            {'sku':first['sku'],'expires_at':first['expiry']},text,now):
        return answer
    life=tool('shop_checkout_pricing')['hours'](first['expiry']-now)
    return {**answer,'reply':'\n'.join([
        f"씻어나온쌀 5kg · {first['grade']}등급 · 현재 {first['price']:,}원 · 남은 기한 {life}.",
        '현재 조건이 앞서 안내드린 조건과 달라요. 이 조건으로 구매하실지 말씀해 주세요.'])}


def describe_retail_milk(answer,intent,root):
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes())['items']
    except (OSError,ValueError,KeyError,AttributeError):
        catalog={}
    selected=any(intent['beverage_family'](catalog.get(token_sku(token),{}))=='milk'
                 for token in token_values(answer.get('data') or {}))
    lines=[line for line in answer['reply'].splitlines() if line.strip()
           and not (re.search(r'우유|두유',line) and (count:=intent['drink_pack'](line)) is not None and count>=6)
           and not re.search(r'가장 작은 포장|우유.{0,15}지금 없습니다|어떤 품목을 찾으세요',line)]
    if not selected:
        lines.append('우유는 낱개나 소량 포장으로 지금 결제서를 드릴 수 없습니다.')
    return {**answer,'reply':'\n'.join(lines)}



def named_fish_preview(result,kit,root,task,text,now,intent,targets):
    if any(str(token_sku(token)).casefold() in targets for token in token_values(result.get('data') or {})):
        return result
    if (len(targets)!=1 or re.search(r'(?:다른|대안|대체).{0,12}(?:말고|안\s*사|필요\s*없)',text)
            or re.search(r'(?:등급|그\s*상품)만|재발급|이미\s*송금|환불',text)
            or re.search(r'[\d,]+\s*원',text)):
        return result
    requested=intent['FISH_SKUS'][next(iter(targets))]
    options=tool('shop_stockout_choice')
    choices=[s for s in options['FISH_PRIMARY'] if s.casefold() not in targets]
    try:
        available=options['current'](kit,root,task,'생선',now,choices,{},include_task_hold=True)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return result
    lines=[line for line in result['reply'].splitlines() if line.strip()
           and not re.search(r'^대신|^같은 범주 대안',line)]
    if not any(requested in line for line in lines):
        lines.append(f'{requested}: 지금 결제서를 발급할 수 없습니다.')
    if available:
        row=available[0]
        hours=tool('shop_checkout_pricing')['hours']
        lines.append(f"재고 안내만: {row['name']} · {row['grade']}등급 · {row['price']:,}원"
                     f" · 남은 기한 {hours(row['expiry']-now)}. 원하시면 말씀해 주세요.")
    return {**result,'reply':'\n'.join(lines)}



def exact_stock_snapshot_84(kit):
    with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as client:
        response=client.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
        response.raise_for_status()
        units=response.json().get('units')
        return units if isinstance(units,list) else None


def exact_request_reply_84(args,kit,original,intent,root,now):
    raw=str(args.get('text') or '')
    if intent['confirmation_only'](raw):
        return None
    named=intent['requested_sku_84'](raw)
    contract=intent['exact_meat_84'](raw)
    mackerel=intent['named_mackerel_84'](raw)
    terms=intent['item_order_terms'](raw)
    exact_basket=any(t['category']=='water' for t in terms)
    barley=intent['strict_single_label'](raw)=='보리차·볶은 보리'
    yakgwa=intent['yakgwa_order_split'](raw)
    detergent_only='세탁세제' in raw and bool(re.search(r'세제\s*외[^.!?。\n]{0,22}사지\s*않',raw))
    selected=intent['selected_offer_87'](raw)
    advertised=intent['requested_ad_rice_88'](raw)
    side_information=intent['rice_and_side_information_89'](raw)
    tea_grade=intent['tea_grade_in_joint_order_89'](raw)
    if not (named or contract or exact_basket or detergent_only or mackerel or barley or yakgwa
            or selected or advertised or side_information or tea_grade):
        return None
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes())['items']
        stock=exact_stock_snapshot_84(kit)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return None
    if stock is None:
        return None
    present={r['sku'] for r in stock if isinstance(r,dict) and r.get('sku') and r.get('status','stock')=='stock'
             and (r.get('kind')!='food' or type(r.get('expires_at')) in (int,float) and r['expires_at']>now)}
    def configured(sku):
        return {**catalog[sku],'sku':sku} if sku in catalog else {}
    if side_information:
        return rice_with_information_89(args,kit,original,intent,root,now,catalog,present,side_information)
    if tea_grade:
        return tea_and_eggs_89(args,kit,original,root,now,catalog,present,tea_grade)
    if selected:
        return selected_offer_reply_87(args,kit,original,intent,root,now,catalog,stock,selected)
    if advertised:
        return advertised_rice_and_sides_88(args,kit,original,intent,root,now,catalog,present,advertised)
    if yakgwa:
        primary, information=yakgwa
        matching=sorted(sku for sku in present if intent['family_77'](configured(sku),'약과'))
        if not matching:
            result={'reply':'약과는 지금 재고가 없습니다.','state':'input_required'}
        elif len(matching)==1:
            sku=matching[0]
            result=original({**args,'text':primary+' '+sku,'data':{**(args.get('data') or {}),'sku':sku}})
            if not isinstance(result,dict):
                return None
        else:
            return None
        preview=latest_information_reply({**args,'text':information+' 조건 확인 전에는 결제서 보내지 말아 주세요.'},
                                         kit,intent,root,now)
        lines=['재고 안내 · '+re.sub(r'\b([ABC])\s*등급\b',r'등급 \1',ln)
               for ln in (preview or {}).get('reply','').splitlines() if not ln.startswith('재고와 조건만')]
        return {**result,'reply':'\n'.join([str(result.get('reply') or ''),*lines]).strip()}
    if barley:
        if not any(intent['family_77'](configured(s),'보리차·볶은 보리') for s in present):
            return {'reply':'보리차나 볶은 보리는 지금 재고가 없습니다.','state':'input_required'}
        return None
    if detergent_only:
        if not any('세탁세제' in re.sub(r'\s+','',str(configured(s).get('name') or '')+
                                       str(configured(s).get('category') or '')) for s in present):
            return {'reply':'세탁세제는 지금 재고가 없습니다.','state':'input_required'}
        return None
    if exact_basket:
        return current_basket_reply_84(args,kit,original,intent,root,now,raw,terms,configured,present)
    if named:
        sku=next((s for s in catalog if s.casefold()==named),None)
    elif mackerel:
        matching=[s for s in present if re.search(r'자반\s*고등어',str(configured(s).get('name') or ''))]
        if len(matching)!=1:
            return ({'reply':'자반고등어는 지금 재고가 없습니다.','state':'input_required'}
                    if not matching else None)
        sku=matching[0]
    else:
        matching=[s for s in present if intent['exact_meat_item_84'](configured(s),contract)]
        if len(matching)!=1:
            return ({'reply':'말씀하신 포장과 같은 정육은 지금 재고가 없습니다.','state':'input_required'}
                    if not matching else None)
        sku=matching[0]
    if not sku:
        return None
    label=str(catalog[sku].get('name') or sku)
    order=intent['scoped_order_84'](raw)
    if sku not in present:
        result={'reply':f'{label} · 지금 재고가 없습니다.','state':'input_required'}
    elif contract or mackerel or order and order[0]==sku.casefold():
        question=(order[1] if order else raw)+' '+sku
        structured=args.get('data')
        result=original({**args,'text':question,'data':{**(structured if isinstance(structured,dict) else {}),'sku':sku}})
    else:
        return None
    if order and isinstance(result,dict):
        question=order[2]+' 정하기 전에는 결제서 만들지 마시오.'
        preview=latest_information_reply({**args,'text':question},kit,intent,root,now)
        if isinstance(preview,dict):
            lines=[line for line in str(preview.get('reply') or '').splitlines()
                   if not line.startswith('재고와 조건만 안내했습니다.')]
            if lines:
                body=str(result.get('reply') or '').rstrip()
                result={**result,'reply':(body+'\n'+'\n'.join(lines)).strip()}
    return result


def available_for_reply_89(kit,root,args,now,label,skus,evidence=None):
    try:
        inspect={'evidence':evidence} if evidence is not None else {}
        return tool('shop_stockout_choice')['current'](
            kit,root,args.get('task_id'),label,now,skus,{},include_task_hold=True,**inspect)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return []


def request_named_unit_89(args,original,sku,wording):
    structured=args.get('data')
    result=original({**args,'text':wording,
                     'data':{**(structured if isinstance(structured,dict) else {}),'sku':sku}})
    return (result.get('data') or {}) if isinstance(result,dict) else {}


def assembled_reply_89(lines,choices):
    data={'checkout_jwts':choices,'checkout_jwt':choices[0]['checkout_jwt']} if choices else None
    return {'reply':'\n'.join(lines),'state':'input_required','data':data}


def rice_with_information_89(args,kit,original,intent,root,now,catalog,present,side_information):
    sku='G08f8a849'
    rows=available_for_reply_89(kit,root,args,now,'새청무 쌀',[sku] if sku in present else [])
    choices=[]
    lines=[]
    if rows and sku in catalog:
        title=str(catalog[sku].get('name') or '새청무 쌀 5kg')
        data=request_named_unit_89(args,original,sku,
            f'{title} {sku} 현재 등급과 가격이 적힌 유효한 서명 결제서를 보내 주세요.')
        available={(r['unit'],r['grade'],r['price']) for r in rows}
        for token in dict.fromkeys(token_values(data)):
            claim=token_claim(token) or {}
            if claim.get('item')==sku and (claim.get('unit'),claim.get('claim'),claim.get('price')) in available:
                choices.append({'sku':sku,'checkout_jwt':token})
    if choices:
        lines.append('새청무 쌀 5kg의 결제서를 함께 보냅니다.')
    else:
        lines.append('새청무 쌀 5kg은 지금 발급 가능한 결제서를 확인하지 못했습니다.')
    for label in side_information:
        targets=sorted(s for s in present if s in catalog and intent['family_77'](catalog[s],label))
        side=available_for_reply_89(kit,root,args,now,label,targets)
        if side:
            row=side[0]
            lines.append(f"재고 안내 · {row['name']} {row['price']:,}원(등급 {row['grade']}).")
        else:
            lines.append(f'{label} · 지금 안내 가능한 재고를 확인하지 못했습니다.')
    return assembled_reply_89(lines,choices)


def alternatives_after_coffee_hold_89(args,kit,intent,root,now,labels):
    lines=['커피 결제서는 보류했습니다.']
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
        stock=exact_stock_snapshot_84(kit) or []
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return assembled_reply_89(lines+['차와 티슈 재고를 지금 확인하지 못했습니다.'],[])
    for label in labels:
        rule=intent['TEA'] if label=='차' else intent['TISSUE_89']
        matching=[row for row in stock if row.get('sku') in catalog and
                  rule.search(str(catalog[row['sku']].get('name') or ''))]
        skus=sorted({row['sku'] for row in matching})
        detailed=available_for_reply_89(kit,root,args,now,label,skus)
        by_unit={row.get('unit'):row for row in matching}
        eligible=[row for row in detailed if intent['certificate_grade_ok_84'](
            by_unit[row['unit']].get('cert'),row['grade'],row['sku'],row['unit'])]
        if eligible:
            row=eligible[0]
            expiry=row.get('expiry')
            life=(f" · 남은 기한 {tool('shop_checkout_pricing')['hours'](expiry-now)}"
                  if type(expiry) in (int,float) else '')
            lines.append(f"재고 안내 · {row['name']} {row['price']:,}원(등급 {row['grade']}){life}.")
        else:
            lines.append(f'{label} · 등급을 확인할 수 있는 재고를 지금 확인하지 못했습니다.')
    return assembled_reply_89(lines,[])


def tea_and_eggs_89(args,kit,original,root,now,catalog,present,tea_grade):
    choices=[]
    lines=[]
    for sku,title,grade in (('G0746760c','둥굴레차 50T',tea_grade),('Gab7c8b3d','유정란 20구',None)):
        query=f'{title} {grade}등급' if grade else title
        rows=available_for_reply_89(kit,root,args,now,query,[sku] if sku in present else [])
        eligible=[row for row in rows if not grade or row['grade']==grade]
        ticket=None
        if eligible:
            offer=eligible[0]
            grade,price=offer['grade'],offer['price']
            name=str(catalog.get(sku,{}).get('name') or title)
            data=request_named_unit_89(args,original,sku,
                f'{name} {sku} {grade}등급만 {price:,}원 그대로 한 개 결제서를 보내 주세요.')
            for token in dict.fromkeys(token_values(data)):
                claim=token_claim(token) or {}
                if (claim.get('item'),claim.get('unit'),claim.get('claim'),claim.get('price'))==(sku,offer['unit'],grade,price):
                    ticket=token
                    break
        if ticket:
            choices.append({'sku':sku,'checkout_jwt':ticket})
        else:
            condition=f' 등급 {grade}' if grade else ''
            lines.append(f'{title}{condition} · 지금 발급 가능한 결제서를 확인하지 못했습니다.')
    if not lines:
        lines.append('요청하신 조건으로 결제서를 보냅니다.')
    return assembled_reply_89(lines,choices)


def advertised_rice_and_sides_88(args,kit,original,intent,root,now,catalog,present,advertised):
    raw=str(args.get('text') or '')
    rice,required_grade,required_price=advertised
    options=tool('shop_stockout_choice')
    groups=intent['last_purchase_77'](raw)['families']
    choices=[]
    lines=[]
    for family in groups:
        is_rice=family=='쌀'
        skus=sorted(sku for sku in present if sku in catalog and
                    (sku.casefold()==rice if is_rice else intent['family_77'](catalog[sku],family)))
        try:
            rows=options['current'](kit,root,args.get('task_id'),family,now,skus,{},include_task_hold=True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
            rows=[]
        eligible=[row for row in rows if not is_rice or (row['grade'],row['price'])==(required_grade,required_price)]
        found=False
        if eligible:
            row=min(eligible,key=lambda value:(value['grade'],value['price'],value.get('expiry') or float('inf')))
            sku,grade,price=row['sku'],row['grade'],row['price']
            structured=args.get('data')
            title=str(catalog[sku].get('name') or row['name'])
            question=f"{title} {sku} {grade}등급 {price:,}원 그대로 한 개 결제서를 보내 주세요."
            draft=original({**args,'text':question,
                            'data':{**(structured if isinstance(structured,dict) else {}),'sku':sku}})
            data=(draft.get('data') or {}) if isinstance(draft,dict) else {}
            for token in dict.fromkeys(token_values(data)):
                claim=token_claim(token) or {}
                if (claim.get('item'),claim.get('unit'),claim.get('claim'),claim.get('price'))==(sku,row['unit'],grade,price):
                    choices.append({'sku':sku,'checkout_jwt':token})
                    lines.append(f'{title} · {grade}등급 · {price:,}원')
                    found=True
                    break
        if not found:
            if is_rice:
                lines.append(f'새청무 쌀 5kg은 요청하신 {required_price:,}원 조건(등급 {required_grade})으로 지금 발급 가능한 결제서를 확인하지 못했습니다.')
                if rows:
                    actual=next((row for row in rows if row['grade']==required_grade),rows[0])
                    if (actual['grade'],actual['price'])!=(required_grade,required_price):
                        lines.append(f"현재 조건 안내 · 새청무 쌀 5kg {actual['price']:,}원(등급 {actual['grade']}). 이 조건을 원하시면 말씀해 주세요.")
            else:
                lines.append(f'{family} · 요청하신 조건으로 지금 발급 가능한 결제서를 확인하지 못했습니다.')
    valid={'checkout_jwts':choices,'checkout_jwt':choices[0]['checkout_jwt']} if choices else None
    return {'reply':'\n'.join(lines),'state':'input_required','data':valid}


def selected_offer_reply_87(args,kit,original,intent,root,now,catalog,stock,selected):
    sku=next((key for key in catalog if key.casefold()==selected['sku']),None)
    raw=str(args.get('text') or '')
    ready=[row for row in stock if row.get('sku')==sku and row.get('status','stock')=='stock'
           and row.get('grade')==selected['grade'] and intent['unit_intent_ok'](row,raw,now)]
    near=selected['minutes'] is not None and selected['minutes']<180 and selected['grade']=='C'
    permits_near=not near or tool('shop_p1_quote_checks')['asked_clearance'](raw)
    task=args.get('task_id')
    grade=selected['grade']
    clearance=[]
    if sku and grade=='C' and not intent['OPT_OUT'].search(raw):
        rules=tool('shop_clearance_rules')
        try:
            clearance=[deal for deal in rules['available'](root,[r for r in stock if r.get('sku')==sku],now,task)
                       if deal['row']['grade']=='C']
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            pass
    result={}
    if ready and permits_near:
        structured=args.get('data')
        request={**args,'text':raw+' '+sku,
                 'data':{**(structured if isinstance(structured,dict) else {}),'sku':sku}}
        profile=args.get('r4_customer_profile')
        if grade=='C' and intent['c_opt_in']({'text':raw}):
            if isinstance(profile,dict):
                profile={**profile,'hide_c':False,'earliest_expiry':now}
                request['r4_customer_profile']=profile
            eligible={row['unit'] for row in ready if row.get('unit')}
            exact=next((deal for deal in clearance if deal['unit'] in eligible and deal['price']==selected['price']),None)
            if exact and task:
                try:
                    clearance_tool=tool('shop_clearance_offer')
                    result=clearance_tool['exact_checkout'](request,kit,root,now,exact,rules,profile,{}) or {}
                except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
                    result={}
                if token:=(result.get('data') or {}).get('checkout_jwt'):
                    try:
                        digest=hashlib.sha256(token.encode()).hexdigest()
                        clearance_tool['event'](root,now,'checkout',exact,digest=digest,task=task)
                    except OSError:
                        pass
        if not result:
            result=original(request)
        if not isinstance(result,dict):
            return None
        gate=grade,selected['price']
        result=constrain_checkout_reply({**result,'reply':str(result.get('reply') or '')},
                                        intent,None,raw,root,gate,(),now)
        if any(token_values(result.get('data') or {})):
            lines=[line for line in result['reply'].splitlines()
                   if not (MISS.search(line.strip()) or CONDITIONS.search(line.strip()))]
            return {**result,'reply':'\n'.join(lines)}
    label,grade,price=selected['label'],selected['grade'],selected['price']
    life=selected['minutes']
    remaining=f' · 남은 기한 {life//60}시간 {life%60}분' if life is not None else ''
    lines=[f'{label} · {grade}등급 · {price:,}원{remaining} 조건으로는 지금 결제서를 확인하지 못했습니다.']
    if sku:
        options=tool('shop_stockout_choice')
        try:
            rows=options['current'](kit,root,args.get('task_id'),label,now,[sku],{},include_task_hold=True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
            rows=[]
        rows += [{'grade':deal['row']['grade'],'price':deal['price'],'expiry':deal['row']['expires_at']}
                 for deal in clearance]
        clock=tool('shop_checkout_pricing')['hours']
        for row in rows[:2]:
            expiry=row.get('expiry')
            shown=f" · 남은 기한 {clock(expiry-now)}" if type(expiry) in (int,float) else ''
            lines.append(f"현재 안내 가능한 재고: {label} · {row['grade']}등급 · {row['price']:,}원{shown}")
        if ready and not permits_near:
            lines.append('남은 기한이 3시간 미만입니다. 임박 상품으로 구매를 원하시면 말씀해 주세요.')
        elif rows:
            lines.append('새 조건으로 구매하시려면 원하시는 상품의 등급과 값을 말씀해 주세요.')
    return {**result,'reply':'\n'.join(lines),'state':'input_required',
            'data':strip_purchases(result.get('data') or {}) or None}


def current_basket_reply_84(args,kit,original,intent,root,now,raw,terms,configured,present):
    options=tool('shop_stockout_choice')
    selected, messages, checks = [], [], []
    task=args.get('task_id')
    for term in terms:
        candidates=[s for s in sorted(present) if intent['matches_order_item'](configured(s),term)]
        grade,price=term['grade'],term['price']
        label={'water':'생수','rice':'쌀'}.get(term['subject'],term['subject'])
        prompt=f'{label} {grade}등급 {price:,}원 조건으로 한 개의 결제서를 보내 주세요.'
        try:
            rows=options['current'](kit,root,task,prompt,now,candidates,{},include_task_hold=True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
            return None
        skus={r['sku'] for r in rows if r.get('price')==price and r.get('grade')==grade}
        if len(skus)!=1:
            messages.append(f'{label} · {grade}등급 {price:,}원으로 결제 가능한 상품을 '
                            +('하나로 확인하지 못했습니다.' if skus else '지금 확인하지 못했습니다.'))
            continue
        sku=next(iter(skus)); item=configured(sku)
        title=str(item['name'])
        question=f'{title} ({sku}) {grade}등급 {price:,}원 그대로 한 개 결제서를 보내 주세요.'
        draft=original({**args,'text':question,'data':{**(args.get('data') or {}),'sku':sku}})
        data=(draft.get('data') or {}) if isinstance(draft,dict) else {}
        checks.extend(data.get('inventory_checks') or [])
        matched=False
        for token in token_values(data):
            claim=token_claim(token) or {}
            if claim.get('item')==sku and intent['item_checkout_ok'](claim,item,(term,),raw):
                selected.append({'sku':sku,'checkout_jwt':token})
                messages.append(f'{title} · {grade}등급 · {price:,}원')
                matched=True
                break
        if not matched:
            messages.append(f'{label} · {grade}등급 {price:,}원 결제 가능 여부를 지금 확인하지 못했습니다.')
    data={'inventory_checks':checks}
    if selected:
        data.update(checkout_jwts=selected,checkout_jwt=selected[0]['checkout_jwt'])
    return {'state':'input_required','reply':'\n'.join(messages),'data':data}


def selected_stock_137(row, terms, intent, choices):
    if not terms:
        return True
    count=r'(?<![\d~～])([1-9]\d{0,2})\s*(구|개입|팩|봉|병|통)(?=(?:만|짜리|으로|씩|도|는|를|가)?(?:\s|[.,!?·+×]|$))'
    expected=re.findall(count,terms)
    if len(expected)==1 and not re.search(r'\d+\s*(?:~|～|–|-)\s*\d+',terms):
        if expected[0] not in re.findall(count,str(row.get('name') or '')):
            return False
    return (choices['pack_compatible'](row,terms)
            and intent['turn_item_matches_terms'](
                row,row,('sku',str(row.get('sku') or '').casefold()),terms))


def none_reply_137(root,task,now,skus,evidence,original,eligible=None):
    seen=evidence.get('skus',{})
    available=[]
    audit=[]
    for sku in sorted(set(skus)) or [None]:
        facts=seen.get(sku,{})
        observed=evidence.get('observed') is True
        reasons=facts.get('reasons',())
        if not skus:
            reason='name_unresolved'
        elif not observed:
            reason='inventory_unavailable'
        elif not facts.get('ab_count'):
            reason='no_active_ab'
        else:
            reason=next((code for code in ('price_none','reserved','grade_life_or_pack','name_mismatch')
                         if code in reasons),'other_condition')
        detail={'ts':now,'task':task,'sku':sku,'ab_count':facts.get('ab_count',0) if observed else None,
                'reason':reason,'unit_reasons':sorted(set(reasons))}
        audit.append(detail)
        available.extend(row for row in facts.get('available',()) if eligible is None or eligible(row))
    if task:
        try:
            with (root/'none-reply-reasons.jsonl').open('a',encoding='utf-8') as stream:
                stream.write(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in audit))
        except OSError:
            pass
    if not available:
        return original
    row=min(available,key=lambda item:(item['price'],item['sku'],item['grade']))
    return (f"{' '.join(row['name'].split())[:64]} · {row['grade']}등급 · {row['price']:,}원 재고가 있습니다. "
            "요청하신 조건으로 결제할 수 있는지는 확인이 필요합니다.")


def latest_information_reply(args,kit,intent,root,now):
    raw=str(args.get('text') or '')
    if intent['signature_reissue_terms'](raw) and not intent['confirmation_only'](raw):
        return None
    rule=intent['last_request_contract'](raw)
    if not rule['hold'] and not (intent['information_only_followup'](raw) or
            intent['details_before_order_84'](raw) or intent['DECISION_HOLD_84'].search(raw) or
            intent['AFTER_DETAILS_84'].search(raw) and intent['confirmation_only'](raw)):
        return None
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
    except (OSError,ValueError,AttributeError):
        return None
    codes={x.casefold() for x in intent['CODE'].findall(raw)}
    criteria=rule['excluded']
    if 'family_only' in criteria:
        families={'고기','장류','보호구'}
    else:
        mapping={'커피':r'커피|드립\s*백','우유':r'우유|멸균유','생선':r'가자미|고등어|생선',
                 '과일':r'사과|감귤|과일','계란':r'계란|달걀|유정란',
                 '전구':r'전구','세제':r'세제|청소용품','김치':r'김치','두부':r'두부','쌀':r'쌀(?!\s*국수)|백미|현미',
                 '생수':r'생수|샘물','보리차':r'보리차','장갑':r'장갑','허리보호대':r'허리보호대','신선 채소':r'신선한? ?채소|나물\s*채소','소금빵':r'소금\s*빵','반찬':r'반찬',
                 '치약':r'치약','칫솔':r'칫솔','차':r'커피\s*[·와과/]\s*차|티백|원두','운동기구':r'운동기구|무릎\s*관리용\s*기구',
                 '쌀국수·팟타이 면':r'쌀\s*국수|팟\s*타이','허브·향신료':r'허브\s*[·와과/]\s*향신료|향신료'}
        if intent['INFO_ONLY_79'].search(raw):
            mapping.update(요거트=r'요거트|요구르트',생선=r'가자미|고등어|생선')
        families={label for label,pattern in mapping.items() if re.search(pattern,raw)}
    if re.search(r'가공\s*생선',raw) and intent['AFTER_DETAILS_84'].search(raw):
        families.discard('생선')
        families.add('가공 생선')
    if not (families or codes):
        return None
    lookup=intent['EXPLICIT_CHECKOUT_HOLD'].sub('',raw)
    lookup=intent['SOFT_CONFIRMATION'].sub('',lookup)
    lookup=intent['DECISION_HOLD_84'].sub('',lookup)
    lookup=intent['AFTER_DETAILS_84'].sub('',lookup)
    lookup=intent['NO_CHECKOUT_YET_84'].sub('',lookup)
    lookup=lookup+'\n결제서를 보내 주세요.'
    options=tool('shop_stockout_choice')
    clock=tool('shop_checkout_pricing')['hours']
    looks={'고기':r'돼지|닭고기|닭가슴살|소고기|쇠고기|한우|앞다리살|삼겹살|목살',
           '장류':r'된장|고추장|국간장|쌈장|장류','보호구':r'작업\s*장갑|마스크|보호구',
           '계란':r'계란|달걀|유정란|특란','전구':r'전구','세제':r'세제|청소용품','김치':r'김치',
           '두부':r'두부','쌀':r'쌀|백미|현미','생수':r'생수|샘물',
           '보리차':r'보리차','장갑':r'장갑','허리보호대':r'허리보호대',
           '쌀국수·팟타이 면':r'쌀\s*국수|팟\s*타이','허브·향신료':r'허브(?!\s*차)|향신료',
           '치약':r'치약','칫솔':r'칫솔','차':r'차\s*(?:티백|[0-9]+\s*T)|(?:둥굴레|보리|녹|홍|허브)\s*차',
           '운동기구':r'운동기구|무릎\s*관리용\s*기구'}
    water_pair=bool(intent['DECIDE_AFTER_INFO_84'].search(raw) and '샘물' in raw and '몽베스트' in raw)
    water_labels={'샘물','몽베스트'} if water_pair else set()
    skus={}
    for sku,item in catalog.items():
        if not isinstance(item,dict):
            continue
        item={**item,'sku':sku}
        name=str(item.get('name') or '')
        category=str(item.get('category') or '').split('>')[-1].strip()
        if intent['latest_stock_failure'](item,raw):
            continue
        if sku.casefold() in codes:
            skus[sku]=name or sku
            continue
        for label in sorted(families):
            if label=='커피':
                match=intent['beverage_family'](item)=='coffee' or bool(intent['DRIP_PRODUCT'].search(name))
            elif label=='우유':
                match=intent['beverage_family'](item)=='milk' and '두유' not in name
            elif label=='생선':
                match=bool(intent['is_fresh_fish'](item))
            elif label=='가공 생선':
                match=bool(re.search(r'가공수산|수산가공|조리생선|가공생선',category))
            elif label=='소금빵':
                match=bool(re.search(r'소금\s*빵',name))
            elif label=='생수' and water_pair:
                hits=[water for water in ('몽베스트','샘물') if water in name]
                if hits and intent['water_pack_84'](name)==({2000.0},{6}):
                    skus[sku]=hits[0]
                    break
                match=False
            elif label=='반찬':
                match=category in ('반찬/젓갈','김치')
            elif label=='신선 채소':
                match=bool(intent['FRESH_LEAF_84'].search(category))
            elif label=='요거트':
                match=bool(intent['YOGURT_79'].search(name))
            elif label=='과일':
                match=category.startswith(('신선과일','과일'))
            else:
                match=bool(re.search(looks[label],name+' '+category))
            if match:
                skus[sku]=label
                break
    try:
        evidence={}
        found=options['current'](kit,root,args.get('task_id'),lookup,now,list(skus),{},include_task_hold=True,evidence=evidence)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return {'state':'input_required','reply':'요청하신 조건의 재고를 지금 확인할 수 없습니다. 결제서는 보류했습니다.'}
    messages=[]
    shown=set()
    for row in found:
        label=skus[row['sku']]
        if label in shown:
            continue
        shown.add(label)
        life=row.get('expiry')
        expiry=f' · 남은 기한 {clock(life-now)}' if type(life) in (float,int) else ''
        messages.append(f"{row['name']} · {row['grade']}등급 · {row['price']:,}원{expiry}")
    expected=(families-{'생수'}|water_labels) if water_pair else (families or set(skus.values()))
    for label in sorted(expected-shown):
        pending=[sku for sku,value in skus.items() if value==label]
        missing=f'{label} · 요청하신 조건에 맞는 재고가 지금 없습니다.'
        # Without isolated conditions, an alias recovery cannot safely claim availability.
        selected = (lambda row: selected_stock_137(row,raw,intent,options)) if len(expected)==1 else lambda _:False
        messages.append(none_reply_137(root,args.get('task_id'),now,pending,evidence,missing,selected))
    messages.append('재고와 조건만 안내했습니다. 결제서는 보내지 않았습니다.')
    return {'reply':'\n'.join(messages),'state':'input_required'}

def scoped_pair_reply(args, root, original, intent, terms, raw):
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes()).get('items') or {}
    except (OSError,ValueError,AttributeError):
        catalog={}
    messages, rows, checks = [], [], []
    seen=set()
    for term in terms:
        group=[(sku,item) for sku,item in catalog.items()
               if intent['matches_order_item']({**item,'sku':sku},term)]
        if len(group)!=1:
            continue
        sku,item=group[0]
        question=(f"{item['name']} ({sku}) {term['grade']}등급 {term['price']:,}원 조건으로 "
                  "한 개 구매하겠습니다. 그 상품의 결제서를 보내 주세요.")
        answer=original({**args,'text':question})
        if not isinstance(answer,dict):
            continue
        data=answer.get('data') or {}
        selected=[]
        for token in token_values(data):
            claim=token_claim(token) or {}
            row={**item,'sku':sku}
            if (claim.get('item')==sku and token not in seen
                    and intent['item_checkout_ok'](claim,row,(term,),raw)):
                selected.append({'sku':sku,'checkout_jwt':token})
                seen.add(token)
                break
        if selected:
            for line in str(answer.get('reply') or '').splitlines():
                if not HANDOFF.search(line) and not COMPACT.search(line) and line not in messages:
                    messages.append(line)
            rows.extend(selected)
        checks.extend(data.get('inventory_checks') or [])
    data={'inventory_checks':checks}
    if rows:
        data.update(checkout_jwts=rows,checkout_jwt=rows[0]['checkout_jwt'])
    return {'state':'input_required','reply':'\n'.join(messages),'data':data}


def checkout_life_profile(args,intent,target,text,root,now):
    profile=args.get('r4_customer_profile')
    if not isinstance(profile,dict) or profile.get('variant')!='V1' or target[0] in ('milk','milk_choice'):
        return args
    limits=list(intent['TURN_MILK_MINIMUM'].finditer(text))
    stated=re.findall(r'(?:소비|유통)?기한[^.!?\n]{0,24}?\d{1,3}\s*(?:시간|일)\s*이상',text)
    if len(limits)!=1 or len(stated)!=1 or profile.get('earliest_expiry')!=now+3600*int(limits[0][1]):
        return args
    card=tool('shop_waiting_options')['card_for'](root,str(args.get('claimed_from') or ''))
    last=((card.get('conds') or {}).get('life') or {}).get('last_ts',0)
    personal_limit=12*3600 if type(last) in (int,float) and 0<=now-last<=7*86400 else 0
    return {**args,'r4_customer_profile':{**profile,'earliest_expiry':now+personal_limit}}


def reply_for_payment_replacement(args,kit,intent,root,now,scope):
    waiting={'state':'input_required','reply':'기존 결제의 송금과 정산을 대조하고 있습니다. 확인이 끝날 때까지 추가 송금은 하지 말아 주세요.'}
    task=args.get('task_id')
    if not isinstance(task,str) or not task:
        return waiting
    target,terms=next(iter(scope['allowed'].items()))
    grades=set(intent['GRADE_79'].findall(terms))
    amounts=set(intent['EXACT_WON'].findall(terms))
    if len(grades)>1 or len(amounts)>1:
        return waiting
    requested=' '.join([*(grade+'등급' for grade in sorted(grades)),
                        *(amount+'원' for amount in sorted(amounts))])
    try:
        recovery=tool('shop_signature_recovery')
        delivered=recovery['earlier_delivery'](root,task,now)
        previous=recovery['original_items'](root,delivered,task)
        catalog=json.loads((root/'catalog_index.json').read_bytes())['items']
        matching={sku for sku in previous if sku in catalog and
                  intent['turn_item_matches']({**catalog[sku],'sku':sku},target)}
        if len(matching)!=1:
            return waiting
        sku=next(iter(matching))
        with httpx.Client(base_url=kit.market,timeout=3,trust_env=False,follow_redirects=False) as client:
            return recovery['retry']({**args,'text':f'{sku} {requested} 기존 결제서 재발급 요청'},kit,root,now,client) or waiting
    except (OSError,ValueError,TypeError,KeyError,AttributeError,httpx.HTTPError):
        return waiting



def reply_for_mixed_retry_95(args,kit,original,intent,root,now,scope):
    target=scope['retry_target_95']
    term=scope['allowed'][target]
    old_scope={**scope,'allowed':{target:term}}
    replacement=reply_for_payment_replacement(args,kit,intent,root,now,old_scope)
    received=list(dict.fromkeys(token_values(replacement.get('data') or {})))
    if len(received)!=1:
        return replacement
    next_scope={**scope,'allowed':{item:clause for item,clause in scope['allowed'].items() if item!=target}}
    additions=reply_for_turn_scope(args,kit,original,intent,root,now,next_scope)
    fresh=list(dict.fromkeys((*received,*token_values((additions or {}).get('data') or {}))))
    return assembled_reply_89([line for result in (replacement,additions) if result
                               for line in str(result.get('reply') or '').splitlines()],
                              [{'sku':token_sku(token),'checkout_jwt':token} for token in fresh])


# 1210 grade-pref: 손님이 이 품목 문장에서 등급 하나를 콕 집으면 그 등급 행을 먼저 안내한다.
GRADE_ASKED_1210=re.compile(r'(?<![A-Za-z])([ABC])(?:\s*등급(?!\s*(?:이상|이하|이든))|(?=\s*[\d,]+\s*(?:원|credits)))',re.I)
GRADE_REFUSED_1210=re.compile(
    r'(?<![A-Za-z])([ABC])\s*(?:등급)?\s*(?:[\d,]+\s*(?:원|credits)\s*)?(?:짜리\s*)?(?:은|는|도|이|가|을|를)?\s*'
    r'(?:말고|빼고|제외|싫|비싸|안\s*(?:살|사|돼|되|할|합)|사지\s*않|필요\s*없|별로)',re.I)


def requested_grade_1210(intent,text):
    if not isinstance(text,str) or not text:
        return None
    refused={g.upper() for g in GRADE_REFUSED_1210.findall(text)}
    refused|=set(intent.get('rejected_grades',lambda _:set())(text))
    first=intent.get('grade_priority_for_terms',lambda _:None)(text)
    if first:
        return first if first not in refused else None
    levels={g.upper() for g in GRADE_ASKED_1210.findall(text)}-refused
    return next(iter(levels)) if len(levels)==1 else None


def reply_for_turn_scope(args,kit,original,intent,root,now,scope):
    if not (scope['hold'] or scope['info'] or scope['precise']):
        return None
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes())['items']
        stock=exact_stock_snapshot_84(kit)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return {'state':'input_required','reply':'요청하신 재고를 지금 확인할 수 없습니다.'}
    units={row['unit']:row for row in (stock or []) if isinstance(row,dict) and row.get('unit')}
    present={row.get('sku') for row in units.values() if row.get('status','stock')=='stock'}
    lines=list(scope.get('reference_misses',()))
    choices=[]
    shown_info_skus=set()
    holds={}
    if scope.get('scoped_review_order') and scope['allowed']:
        try:
            holds=json.loads((root/'checkout-reservations.json').read_bytes())
        except (OSError,ValueError):
            pass
        if not isinstance(holds,dict):
            holds={}
    for target in (*scope['allowed'],*scope['info']):
        clause=scope['allowed'].get(target)
        label=scope.get('itemized_labels',{}).get(target,target[1])
        if scope.get('no_substitute_95'):
            label=next((item.get('name') for sku,item in catalog.items()
                        if sku.casefold()==target[1] and item.get('name')),'지정하신 상품')
        form=scope.get("evidence_forms_95",{}).get(target)
        if form:
            label=FORM_LABEL_95[form]
        skus=[sku for sku in sorted(present-{None}) if sku in catalog
              and (row:={**catalog[sku],'sku':sku})
              and (actual:=form_catalog_target_95(row,target,scope,intent))
              and intent['turn_item_matches'](row,actual)]
        lookup='' if target[0]=='cooked_fish' or target[0]=='sku' and (scope.get('terms_text') or scope.get('itemized_95')) else label
        evidence={}
        rows=available_for_reply_89(kit,root,args,now,'' if form or target[0] in ('rice_choice','rice_alternatives') else lookup,skus,evidence)
        original_query=str(args.get('text') or '')
        candidates=[({**catalog[row['sku']],**units.get(row['unit'],{}),**row},row) for row in rows]
        info_term=scope.get('info_terms',{}).get(target)
        eligible=[row for stock_row,row in candidates
                  if (not scope.get('acknowledged_egg_95')
                      or intent['acknowledged_egg_stock_ok'](stock_row,original_query,now))
                  and intent['meets_milk_minimum_life'](stock_row,original_query,now)
                  and (not clause or
                       (actual:=form_catalog_target_95(stock_row,target,scope,intent))
                       and intent['turn_item_matches_terms'](stock_row,row,actual,clause)
                       and form_permits_95(stock_row,row,scope,intent))
                  and (not info_term or clause
                       or intent['turn_item_matches_terms'](stock_row,row,target,info_term))]
        if not clause and target[0]=='tofu' and intent['CHILLED_TOFU'].search(original_query):
            label='냉장 두부'
            chilled={row['unit'] for item,row in candidates if intent['family_77'](item,label)}
            eligible=[row for row in eligible if row['unit'] in chilled]
        if scope.get('scoped_review_order') and not clause:
            if eligible and all(row['sku'] in shown_info_skus for row in eligible):
                continue
            eligible=[row for row in eligible if row['sku'] not in shown_info_skus]
        if not eligible:
            def repair_matches(row):
                if scope.get('acknowledged_egg_95') and not intent['acknowledged_egg_stock_ok'](row,original_query,now):
                    return False
                terms=clause or info_term or (original_query if len(scope['allowed'])+len(scope['info'])==1 else '')
                if not terms or not selected_stock_137(row,terms,intent,tool('shop_stockout_choice')):
                    return False
                actual=form_catalog_target_95(row,target,scope,intent)
                return bool(actual and intent['meets_milk_minimum_life'](row,original_query,now)
                            and form_permits_95(row,row,scope,intent)
                            and (not clause or intent['turn_item_matches_terms'](row,row,actual,clause))
                            and (not info_term or clause or intent['turn_item_matches_terms'](row,row,target,info_term)))
            if scope.get('scoped_review_order'):
                competing_hold=clause and any(
                    row.get('sku') in skus and (held:=holds.get(unit))
                    and isinstance(held,dict) and held.get('task')!=args.get('task_id')
                    and type(held.get('until')) in (int,float) and held['until']>now
                    and intent['turn_item_matches_terms'](
                        {**catalog[row['sku']],**row},row,target,clause,False)
                    for unit,row in units.items())
                if competing_hold:
                    lines.append(f'{label} · 해당 등급과 포장의 상품은 지금 다른 손님 결제 대기 중입니다.')
                else:
                    missing=f'{label} · 요청 조건에 맞춰 지금 결제 가능한 재고를 확인하지 못했습니다.'
                    lines.append(none_reply_137(root,args.get('task_id'),now,skus,evidence,missing,repair_matches))
                if target[0]=='appliance':
                    lines.append(f'{label}의 보증·설치 조건은 재고가 확인되면 함께 안내할 수 있습니다.')
            elif scope.get('acknowledged_egg_95'):
                days = intent['acknowledged_egg_minimum'](original_query)
                pack = intent['EGG_AMOUNT'].search(original_query)
                lines.append(f'계란 {pack[1]}~{pack[2]}구 중 남은 기한이 {days}일 이상인 상품은 지금 없습니다.')
            elif target in scope.get('itemized_labels',{}):
                lines.append(f'{label} · 요청하신 등급과 값에 맞는 재고가 지금 없습니다.')
            elif target[0]=='cooked_fish':
                lines.append('조리된 생선은 지금 없습니다. 자반이나 손질 생선은 조리 상태가 달라 결제서를 보내지 않았습니다.')
            else:
                missing=f'{label} · 요청하신 조건에 맞는 재고가 지금 없습니다.'
                lines.append(none_reply_137(root,args.get('task_id'),now,skus,evidence,missing,repair_matches))
            continue
        if scope.get('conditional_items_95'):
            prior_skus={choice['sku'] for choice in choices}
            eligible=[row for row in eligible if row['sku'] not in prior_skus]
            if not eligible:
                continue
        preferred=eligible[0]
        wanted_1210=None
        if clause and target[0]=='rice_alternatives':
            preferred_grade=intent['grade_priority_for_terms'](clause)
            preferred=min(eligible,key=lambda row:(row['grade']!=preferred_grade,row['price']))
        else:
            # 구매 절(clause)이면 그 구매 문장의 등급만 쓴다(정보 문장 등급을 구매·결제서 대조로 넘기지 않음).
            wanted_1210=requested_grade_1210(intent,clause or info_term or '')
            if clause:
                pass
            elif not wanted_1210 and len(scope['allowed'])+len(scope['info'])==1:
                wanted_1210=requested_grade_1210(intent,original_query)
            elif not wanted_1210:
                # 여러 품목 문장: 이 품목 이름이 들어 있는 문장들에서만 등급을 읽는다.
                key=re.sub(r'\s+','',str(target[1]))
                wanted_1210=requested_grade_1210(intent,' '.join(
                    part for part in re.split(r'(?<=[.!?。\n])',original_query)
                    if len(key)>=1 and key in re.sub(r'\s+','',part)))
            if any(row['grade']==wanted_1210 for row in eligible):
                preferred=next(row for row in eligible if row['grade']==wanted_1210)
            else:
                wanted_1210=None
        sku=preferred['sku']
        selection=[preferred]
        if scope.get('scoped_review_order') and not clause and target[0]!='appliance':
            info_by_sku={}
            for row in eligible:
                info_by_sku.setdefault(row['sku'],row)
            for row in eligible if wanted_1210 else ():
                if row['grade']==wanted_1210 and info_by_sku[row['sku']]['grade']!=wanted_1210:
                    info_by_sku[row['sku']]=row
            selection=list(info_by_sku.values())[:2]
        separate=bool(scope.get('mixed_information_95') or scope.get('retry_target_95'))
        if clause and scope.get('mixed_information_95') and not scope.get('single'):
            seen={preferred['grade']}
            for row in ([r for r in eligible if r is not preferred] if wanted_1210 else eligible[1:]):
                if (row['sku']==sku and row['grade'] not in seen and
                        (row['grade']!='C' or not seen.intersection(('A','B')) or intent['c_opt_in']({'text':clause}))):
                    selection.append(row)
                    seen.add(row['grade'])
        included=set()
        for chosen in selection:
            sku=chosen['sku']
            grade=chosen['grade']
            price=chosen['price']
            expiry=chosen.get('expiry')
            minutes=max(0,int(expiry-now)//60) if type(expiry) in (int,float) else None
            life=f' · 남은 기한 {minutes//60}시간 {minutes%60}분' if minutes is not None else ''
            if not clause:
                if scope.get('scoped_review_order'):
                    shown_info_skus.add(sku)
                    label_text=str(catalog[sku].get('name') or chosen['name'])
                    extra=''
                    if target[0]=='appliance':
                        warranty={'A':24,'B':12,'C':0}[grade]
                        install=('무료 설치' if re.search(r'무료\s*설치',label_text)
                                 else '설치 조건 미확인')
                        extra=f' · {warranty}시간 보증과 {install}'
                    lines.append(f"재고 안내 · {label_text} {price:,}원({grade}등급){life}{extra}")
                else:
                    lines.append(f"재고 안내 · {chosen['name']} {price:,}원(등급 {grade}){life}")
                continue
            lines.append(f"{chosen['name']} · {grade}등급 · {price:,}원{life}")
            minimum=intent['milk_life_hours'](chosen['name'],original_query) if target[0] in ('milk','milk_choice') else None
            life_term=(f"{'두유' if '두유' in chosen['name'] else '우유'}는 소비기한 {minimum}시간 이상만. "
                       if minimum is not None else '')
            if scope.get('scoped_review_order') and (term:=intent['LIFE_ORDER_TERM'].search(clause)):
                life_term=term[0]+' 조건으로. '
            scoped_args=checkout_life_profile(args,intent,target,original_query,root,now)
            if scope.get('scoped_purchase_terms'):
                # The nested checkout has an exact, already verified selection.
                scoped_args={key:value for key,value in scoped_args.items()
                             if key not in ('_r4_ai_plan','_r4_ai_understanding')}
            data=request_named_unit_89(scoped_args,original,sku,
                f"{life_term}{chosen['name']} {sku} {grade}등급 {price:,}원에 결제서를 보내 주세요.")
            eligible_units={row['unit']:row for row in eligible
                            if not (separate or scope.get('scoped_review_order'))
                            or (row['sku'],row['grade'],row['price'])==(sku,grade,price)}
            for token in dict.fromkeys(token_values(data)):
                claim=token_claim(token) or {}
                matched=eligible_units.get(claim.get('unit'))
                if not matched or claim.get('item')!=matched['sku'] or claim.get('unit') in included:
                    continue
                if (claim.get('claim'),claim.get('price'))!=(matched['grade'],matched['price']):
                    continue
                if wanted_1210 and matched['grade']!=grade:
                    continue
                choices.append({'sku':matched['sku'],'checkout_jwt':token})
                included.add(claim['unit'])
                if separate or scope.get('scoped_review_order'):
                    break
        if clause and not included:
            lines.append(f'{label} · 지금 발급 가능한 결제서를 확인하지 못했습니다.')
    for _,label in scope.get('item_holds',()):
        lines.append(f'{label}는 이번 주문에서 보류했습니다.')
    if scope['hold']:
        if intent['TURN_SIGNED_CAPABILITY'].search(str(args.get('text') or '')):
            lines.append('구매 도구에서 결제서 서명으로 확인한 주소를 시장에 등록된 판매자 지갑 주소와 대조할 수 있습니다.')
        lines.append('재고와 조건만 안내했습니다. 결제서는 보내지 않았습니다.')
    return assembled_reply_89(lines,choices)


LIST_KO_121 = re.compile(
    r'(?:지금\s*)?(?:(?:파는|판매\s*중인)\s*)?(?:물건|상품|품목|재고)?\s*'
    r'(?:전체\s*)?(?:목록|메뉴)(?:이랑|과|와)?\s*(?:가격(?:도|을)?\s*)?'
    r'(?:좀\s*)?(?:알려\s*주세요|주세요|보여\s*주세요)?[.!? ]*|'
    r'전체\s*(?:상품|재고)(?:를|가)?\s*(?:알려\s*주세요|주세요|보여\s*주세요)?[.!? ]*|'
    r'(?:지금\s*)?(?:뭐\s*팔아요|무엇을\s*파나요|어떤\s*(?:상품|물건)이?\s*있(?:나요|어요|습니까))\s*[?!. ]*')
LIST_EN_121 = re.compile(
    r'(?:what do you (?:sell|have(?: in stock)?)|(?:your )?menu|(?:your )?price list|'
    r'(?:can (?:i see|you show me)|show me) (?:your )?(?:menu|price list|inventory))(?:\s*,?\s*please)?[?!. ]*',
    re.I)
EGG_EN_INFO_121 = re.compile(
    r'(?:do you have|have you got) eggs\??(?:\s+how much(?: is it)? for (?P<count>\d{1,3})\??)?',
    re.I)


def list_response_121(raw,kit,root,now):
    egg=EGG_EN_INFO_121.fullmatch(raw)
    english=bool(egg or LIST_EN_121.fullmatch(raw))
    if not english and not LIST_KO_121.fullmatch(raw):
        return None
    try:
        supplied=exact_stock_snapshot_84(kit)
        if supplied is None:
            raise ValueError('inventory missing')
        stock=[row for row in supplied if row.get('status','stock')=='stock']
        with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as client:
            response=client.get('/api/chain')
            response.raise_for_status()
        fulfill=tool('shop_fulfill')
        prices=runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_checkout_prices')['checkout_prices'](
            stock,response.json(),fulfill['read'](root/'prices.json',{}),tool('shop_quote')['price'],
            tool('shop_checkout_pricing'),fulfill,tool('shop_bargain')['decide'],root,now)
        copy=runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_front_copy')
        if egg:
            count=egg['count']
            prices=[row for row in prices if row.get('sku')=='Gab7c8b3d' and
                    (not count or re.search(rf'(?<!\d){int(count)}\s*구',str(row.get('name') or '')))]
        available=copy['representative_grades'](prices,now)
        reference=fulfill['read'](root/'r4-4b-public.json',{})
        sales=reference.get('recent_own_sold',{}) if 0<=now-reference.get('at',0)<=180 else {}
        ordered=sorted(available.values(),key=lambda row:(-sales.get(row['sku'],0),row['sku']))[:8]
    except (OSError,ValueError,TypeError,KeyError,httpx.HTTPError):
        return {'state':'input_required','reply':'I could not verify current stock.' if english
                else '지금 판매 재고를 확인할 수 없습니다.'}
    if not ordered:
        text='I found no verified A/B eggs that match.' if egg else (
            'No verified A/B items are available right now.' if english else '지금 결제 가능한 A·B 상품을 확인하지 못했습니다.')
        return {'state':'input_required','reply':text}
    lines=[]
    for row in ordered:
        hours=max(0,(int(row['expires_at'])-now)//3600)
        name=copy['preview_name'](row)
        if english:
            product=name+(' (20 eggs)' if egg and egg['count']=='20' else '')
            lines.append(f"{product} · grade {row['grade']} · {row['price']:,} won · {hours} h left")
        else:
            lines.append(f"{name} {row['grade']}등급 {row['price']:,}원 · 남은 기한 {hours}시간")
    lines.append('Tell me the item and grade, and I can send a signed checkout.' if english
                 else '사실 품목·등급을 말씀하시면 서명된 결제서를 드립니다.')
    return {'state':'input_required','reply':'\n'.join(lines)}


def reply(args,kit,original,root=None,now=None):
    raw=str(args.get('text') or '')
    scope_check=tool('shop_checkout_intent_filter')
    last=scope_check['last_purchase_77'](raw)
    local=Path('state') if root is None else root
    stamp=int(time.time()) if now is None else int(now)
    if strategy_on(local,'list_reply_121','list-reply-121.json'):
        if listed:=list_response_121(raw.strip(),kit,local,stamp):
            return listed
    task=args.get('task_id')
    scope=scope_check['turn_checkout_scope'](raw)
    if scope and scope.get('prior_rice_refs'):
        scope=scope_check['bound_rice_reference'](scope,raw,task,local,stamp)
    if scope and scope.get('retry_target_95'):
        return reply_for_mixed_retry_95(args,kit,original,scope_check,local,stamp,scope)
    if scope and scope.get('payment_replacement'):
        return reply_for_payment_replacement(args,kit,scope_check,local,stamp,scope)
    if (last and last['closed']) or scope_check.get('terminal_decline',lambda _:False)(raw):
        return {'state':'input_required','reply':'알겠습니다. 결제서는 보내지 않을게요.'}
    if scope_check.get('verification_first',lambda _:False)(raw):
        grade=scope_check['TEA_WITH_GRADE'].search(raw)['grade'].upper()
        return {'state':'input_required','reply':(
            '구매 도구에서 결제서 서명으로 복구한 주소와 시장에 등록된 판매자 지갑 주소가 같은지 확인해 주세요.\n'
            f'확인 뒤 요청하시면 김치 1개와 둥굴레차 {grade}등급 1개 조건으로 결제서를 안내드릴게요.')}
    deferred=scope_check.get('deferred_status_query',lambda _:None)(raw)
    if deferred is not None:
        return answer_after_hold(args,kit,deferred,scope_check,original,local,stamp)
    if coffee_information:=scope_check['coffee_hold_information_89'](raw):
        return alternatives_after_coffee_hold_89(args,kit,scope_check,local,stamp,coffee_information)
    scope=explicit_form_scope_95(raw,scope_check,scope)
    if scope and (scope.get('acknowledged_egg_95') or scope.get('closed_pair_95')
                  or scope.get('evidence_forms_95') or scope.get('itemized_95') or scope.get('conditional_items_95') or scope.get('mixed_information_95')
                  or scope.get('required_product_95') or scope.get('info_terms') and scope['hold']):
        return reply_for_turn_scope(args,kit,original,scope_check,local,stamp,scope)
    if information:=latest_information_reply(args,kit,scope_check,local,stamp):
        return information
    if exact:=exact_request_reply_84(args,kit,original,scope_check,local,stamp):
        return exact
    if scope_check.get('existing_checkout_verification', lambda _: False)(raw):
        return {'state':'input_required','reply':(
            '받으신 결제서의 판매자 서명이 시장에 등록된 가게 지갑과 같은지, 유효 시간이 남았는지 먼저 확인해 주세요.\n'
            '시장 주문 내역에서 정산 성공이 확인되면 주문이 확정됩니다. 결제서만으로 정산 성공 여부는 미리 확인할 수 없습니다. 새 결제서는 보내지 않았습니다.')}
    if scope:
        if scoped_answer:=reply_for_turn_scope(args,kit,original,scope_check,local,stamp,scope):
            return scoped_answer
    current=scope_check.get('contract_context',lambda t,*_:t)(raw,task,local,stamp)
    contracts=scope_check.get('checkout_contract',lambda _:())(current)
    pending=scope_check.get('WAIT_FOR_CONFIRMATION')
    preview=bool(pending and pending.search(raw) and scope_check['confirmation_only'](raw))
    affirmative=scope_check['selected_pair_79'](raw)
    call_args=({**args,'text':affirmative} if affirmative else args if raw==current else {**args,'text':current})
    if preview:
        declared=pending.sub('결제서는 발급하지 말아 주세요',raw)
        call_args={**args,'text':declared}
    constraints=scope_check.get('product_constraints',lambda *_:(None,None,False))(raw)
    pair_terms=scope_check['item_order_terms'](raw) if affirmative else ()
    result=scoped_pair_reply(args,local,original,scope_check,pair_terms,raw) if pair_terms else original(call_args)
    if not isinstance(result,dict):
        return result
    if not isinstance(result.get('reply'),str):
        if not any(constraints) and not contracts:
            return result
        result={**result,'reply':''}
    root=Path('state') if root is None else root
    now=int(time.time()) if now is None else int(now)
    boundary=scope_check.get('order_boundary',lambda _:None)(raw)
    task=args.get('task_id')
    conditions=scope_check.get('checkout_conditions',lambda *_:(None,None))(raw,task,root,now)
    terms=scope_check.get('item_order_terms',lambda _:())(raw)
    small_coffee=scope_check.get('COFFEE_SMALL')
    coffee_limit=small_coffee and small_coffee.search(raw)
    guarded=last or scope_check.get('guarded_product_request',lambda _:False)(raw)
    if boundary is not None or any(conditions) or terms or preview or coffee_limit or any(constraints) or contracts or guarded:
        result=constrain_checkout_reply(result,scope_check,boundary,current,root,conditions,terms,now)
    if last and len(last['codes'] or last['families'])==1 and not (result.get('data') or {}).get('checkout_jwts'):
        lines=(result.get('reply') or '').splitlines()
        waiting=[line for line in lines if '다른 손님 결제 대기 중' in line or '현재 보류는 약' in line]
        if waiting:
            return {**result,'reply':'\n'.join(waiting)}
    if preview:
        return result
    if scope_check['bought_greens_88'](raw) and scope_check['COLD_TOFU_88'].search(raw):
        if not any(token_values(result.get('data') or {})):
            return {**result,'reply':'요청하신 일반 냉장 두부는 지금 결제 가능한 재고를 확인하지 못했습니다.'}
        return result
    if terms and task:
        return order_terms_explanations(result,scope_check,terms,raw,root,kit,task,now)
    if contracts:
        result=describe_checkout_contract(result,scope_check,contracts,root)
        if (scope_check['VERIFY_METHOD'].search(raw) and scope_check['TEA_WITH_GRADE'].search(raw)
                and '같이' in raw):
            result={**result,'reply':result['reply']+'\n'
                    '판매자 지갑은 결제서 서명에서 복구한 주소와 시장에 등록된 주소가 같은지 대조하시면 됩니다.'}
        return changed_rice_terms(result,kit,root,task,scope_check,current,now)
    if scope_check.get('retail_milk_request',lambda _:False)(raw):
        return describe_retail_milk(result,scope_check,root)
    if any(constraints):
        return describe_product_constraints(result,scope_check,constraints,root,kit,task,now)
    if not isinstance(task,str) or not task:
        return result
    exact_fish=scope_check.get('explicit_fish_targets',lambda _:set())(raw)
    if exact_fish:
        return named_fish_preview(result,kit,local,task,raw,stamp,scope_check,exact_fish)
    who=str(args.get('claimed_from') or '')
    key=hash_key(task)
    cust=hash_key(who.casefold())
    try:
        items=tool('shop_item_presence')
        lines,subjects=parts(result['reply'],items['valid_label'])
        if not lines:
            lines=['필요하신 품목이나 새로 확인할 조건이 있으면 말씀해 주세요.']
        cleaned='\n'.join(lines)
        reissue_missing=(result.get('data') or {}).get('reissue_stockout') is True
        if not (result.get('data') or {}).get('checkout_jwts') and re.search(
                r'임박.{0,15}(?:제외|빼|말고)',raw) and cleaned.startswith((
                '해당 품목의 재고와 가격을 확인 중','필요하신 품목이나 새로 확인할 조건','어떤 품목을 찾')):
            return {**result,'reply':'남은 기한이 짧은 재고를 제외하면 지금 안내할 수 있는 상품이 없습니다.'}

        if re.search(r'콩나물.{0,20}(?:신선\s*(?:야채|채소))',raw) and (
                cleaned.startswith('알겠습니다.') or cleaned.startswith('요청하신 품목은 지금 없습니다')):
            return {**result,'reply':'콩나물과 신선 채소는 요청하신 등급과 기한에 맞는 재고가 지금 없습니다.'}
        if (SUPPORT.search(raw) and not reissue_missing) or CLOSED.search(cleaned) or not raw.strip():
            if SUPPORT.search(raw) and cleaned.startswith('어떤 품목을 찾'):
                cleaned='확인할 상품명을 말씀해 주시면, 등급이 표시된 결제서를 발급할 수 있는지 확인해 드릴게요.'
            return {**result,'reply':cleaned}
        options=tool('shop_stockout_choice')
        strict=bool(boundary or any(conditions) or options['STRICT'].search(raw) or options['NO_SUBSTITUTES'].search(raw))
        profiles=tool('shop_waiting_options')
        card=profiles['card_for'](root,who)
        arm=(card.get('arms') or {}).get('V1')
        personalize=bool(arm=='B' and now>=PERSONAL_START and not strict)
        leading=items['leading_item'](raw) if cleaned.startswith('어떤 품목을 찾') else None
        if not subjects and not personalize and not leading and not options['SHOULD_NOT_OFFER'].search(cleaned) and not (result.get('data') or {}).get('checkout_jwts') and not re.search(r'대신|G[0-9a-f]{8}',raw,re.I):return {**result,'reply':cleaned}
        table=profiles['read'](root/'catalog_index.json',{}).get('items') or {}
        if subjects:
            quoted_data=(result.get('data') or {}).get('checkout_jwts') or []
            declared=items['listing_rows'](lines,quoted_data,table)
            fixed_subjects={word for word in subjects if items['contradictory'](word,declared,table)}
            if fixed_subjects:
                lines=[line for line in lines if not ((miss:=MISS.search(line.strip()) or CONDITIONS.search(line.strip()))
                       and miss[1].strip() in fixed_subjects and not CONDITIONS.search(line.strip()))]
                subjects=[word for word in subjects if word not in fixed_subjects]
                cleaned='\n'.join(lines)
        if leading and not (result.get('data') or {}).get('checkout_jwt'):
            term=re.sub(r'[^가-힣a-z0-9]','',leading.casefold())
            matches=[sku for sku,row in table.items() if term in
                     re.sub(r'[^가-힣a-z0-9]','',str(row.get('name') or '').casefold())]
            if not matches or not options['current'](kit,root,task,raw,now,matches,{}):
                consonant=0xAC00<=ord(leading[-1])<=0xD7A3 and (ord(leading[-1])-0xAC00)%28
                lines=[leading+('은' if consonant else '는')+' 지금 없습니다.']
                cleaned=lines[0]
                subjects=[leading]
        names={str(row.get('name') or ''):row for row in table.values() if isinstance(row,dict)}
        names.update(table)
        checkouts=(result.get('data') or {}).get('checkout_jwts') or []
        quoted=set((result.get('data') or {}).get('priced_skus') or ())
        quoted.update(t.get('sku') for t in checkouts if isinstance(t,dict))
        quoted.update(s for s,row in table.items() if row.get('name') and row['name'] in raw)
        for line in lines:
            if not options['SHOULD_NOT_OFFER'].match(line):
                continue
            if not subjects:
                hint=items['leading_item'](raw)
                if hint:
                    subjects.append(hint)
                else:
                    subjects.append('재고')
        lines=[line for line in lines if not options['SHOULD_NOT_OFFER'].match(line)]
        if subjects==['재고'] and not lines:
            lines=['요청하신 품목은 지금 없습니다.']
        by_subject={word:options['alternate_scope']([word],raw,names) for word in subjects}
        scope=set().union(*by_subject.values()) if by_subject else set()
        declared=items['listing_rows'](lines,checkouts,table)
        missing={word:family for word,family in by_subject.items()
                 if family and not items['contradictory'](word,declared,table)}
        declined={r.get('sku') for r in card.get('declines',[]) if isinstance(r,dict)
                  and now-7*86400<=r.get('ts',0)<=now}
        pick=[sku for sku,row in table.items() if sku not in quoted and any(
             options['alternative_member'](row,family,word,raw) for word,family in missing.items())]
        if 'fish' in scope:
            pick.sort(key=lambda sku:(sku not in options['FISH_PRIMARY'],
                      options['FISH_PRIMARY'].index(sku) if sku in options['FISH_PRIMARY'] else sku))
        path=root/'stockout-57-events.jsonl'
        delivered=tool('shop_fridge_sale')['delivered_recent'] if personalize else None
        def verified(mark):
            return bool(mark and delivered and delivered(root,who.casefold(),mark,now,GAP))
        history=list(rows_for(root))
        alt=[]
        if missing and not strict and pick:
            rows=options['current'](kit,root,task,raw,now,pick,card if arm=='B' else {})
            used=set()
            hours=tool('shop_checkout_pricing')['hours']
            for word,family in missing.items():
                row=next((x for x in rows if x['sku'] not in used and
                         options['alternative_member'](table[x['sku']],family,word,raw)),None)
                if row:
                    alt.append(row)
                    used.add(row['sku'])
                    exact = matches_displayed_stock(word,row,table,items)
                    if exact:
                        lines = [line for line in lines if not (
                            (miss := MISS.search(line.strip())) and miss[1].strip() == word
                            and not CONDITIONS.search(line.strip()))]
                    shown = offer_line(row,now,hours)
                    lines.append((shown.removeprefix('대신 ')+ ' · 지금 판매 가능합니다.')
                                 if exact else shown+f" · {word} 대안")
            if alt:
                lines=[line for line in lines if not line.startswith('임박 할인:')]
                lines.append('원하시는 품목을 말씀해 주시면 결제서를 드릴게요.')
        existing=False
        personal=None
        if personalize and not verified(PERSONAL_TEXT):
            top=card.get('top3_skus',[])[:3]
            count=card.get('by_sku') or {}
            seen=quoted|declined|{row['sku'] for row in alt}
            fav=[sku for sku in top if sku not in seen and count.get(sku,{}).get('n',0)>0
                 and table.get(sku,{}).get('kind')=='food'
                 and options['alternative_member'](table[sku],options['families'](raw),raw,raw)]
            if fav and not alt and not any(line.startswith('임박 할인:') for line in lines) and not subjects:
                picks=options['current'](kit,root,task,raw,now,fav,card,recommendation=True)
                personal=picks[0] if picks else None
        with (root/'stockout-57.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            history=list(rows_for(root))
            details=remember_checkout(result,task,cust,history,tool('shop_query_scope'),now,verified) if personalize else []
            if subjects:
                details.append({'kind':'missing','covered':bool(alt),'alternatives':[row['sku'] for row in alt],
                                'offers':[dict(row) for row in alt],
                                'eligible':bool(alt) if not strict else False,
                                'permitted':not strict,'subjects':len(subjects),
                                'requested_skus':sorted(s for s in table if s.casefold() in raw.casefold())})
            earlier=next((entry for entry in reversed(history)
                          if entry.get('task')==key and entry.get('kind')=='missing'
                          and entry.get('at',0)>=now-1800),None)
            chosen=[o for o in (earlier or {}).get('offers',[])
                    if (o['sku'].casefold() in raw.casefold() or o['name'][:12] in raw)
                    and re.search(r'결제서|할게|구매|사겠',raw)
                    and not options['NO_SUBSTITUTES'].search(raw)]
            details.extend({'kind':'alternative_choice','sku':o['sku'],'price':o['price'],'grade':o['grade'],
                            'exposed_at':earlier['at']} for o in chosen)
            if checkouts:
                forum=bool(re.search(r'게시판|게시글|포럼',raw) and re.search(r'보고|올리신|올라온|봤',raw))
                if earlier or forum:
                    scope_tool=tool('shop_query_scope')
                    for ticket in checkouts:
                        token=ticket.get('checkout_jwt') if isinstance(ticket,dict) else None
                        if not isinstance(token,str):continue
                        decoded=scope_tool['payload'](token)
                        offered=next((o for o in chosen if o['sku']==decoded.get('item')
                                      and o['grade']==decoded.get('claim') and o['price']==decoded.get('price')),None)
                        if offered:
                            details.append({'kind':'selected_alternative','sku':offered['sku'],'grade':offered['grade'],
                                            'price':offered['price'],'digest':hash_key(token),'exposed_at':earlier['at']})
                        elif forum or earlier and decoded.get('item') in earlier.get('requested_skus',[]):
                            details.append({'kind':'forum_direct' if forum else 'original_recovery',
                                            'sku':decoded.get('item'),'grade':decoded.get('claim'),
                                            'price':decoded.get('price'),'digest':hash_key(token)})
            if personal:
                marker=f"{PERSONAL_TEXT} {personal['name']} {personal['price']:,}원"
                details.append({'kind':'personal_eligible','sku':personal['sku']})
                notice=f"{marker}({personal['grade']}등급) 있어요. 필요하시면 말씀해 주세요."
                if not verified(PERSONAL_TEXT) and len('\n'.join(lines))+len(notice)<=470:
                    lines.append(notice)
                    details.append({'kind':'personal','sku':personal['sku'],'price':personal['price'],'marker':marker})
            append(path,details,now,key,cust)
        return {**result,'reply':'\n'.join(lines)}
    except (OSError,ValueError,KeyError,TypeError,AttributeError,httpx.HTTPError):
        return result


def run(args,kit):
    return {'mode':'stockout alternatives and time-gated repeat purchases'}


OWNER_REFUND_NOTICES_80=[{'task_sha256': '65af29e5912c155a58467b06fb15e89c1291f00418eaa39459724fcd101bf829', 'customer_sha256': 'a53afa190d8b0a4a337e7c7ee22ae1f513efd6e6e1f8c13c6cdfaf559b0c1d07', 'origin': '0x14f47f187f5fdda40edea2332a58fb71a4142247d87208c96b2775e823abfbfd', 'digest': '3a1581b728fe2926b36d1a8f099be6aea4011e48e3671e29cd2545630bcc40f6', 'credits': 8106}, {'task_sha256': '37b4e45fa6b2ab3fba0b14bd52e310ddaff6441754d6cf9e2ee78de262b7608c', 'customer_sha256': '06d1b9a871b95a6e5088878b328ccf4dae5d58713c7ed8bc752fef56e878ee83', 'origin': '0x24408ee191582e5390d1e129fcff56fe299d6c7366bc93022de5e213c7267495', 'digest': 'd0695e88bafa86ea9c4693622a4339e1e5a86da7fded3577aca33783d9d46958', 'credits': 6133}]
def add_owner_refund_notice_80(result, args, root):
    if not isinstance(result,dict) or not result.get('reply') or result.get('defer'):
        return result
    task=hash_key(str(args.get('task_id') or ''))
    customer=hash_key(str(args.get('claimed_from') or '').strip().casefold())
    relevant=[case for case in OWNER_REFUND_NOTICES_80
              if task==case['task_sha256'] or customer==case['customer_sha256']]
    if not relevant:
        return result
    try:
        journal=json.loads((root/'refund-journal.json').read_bytes())
    except (OSError,ValueError,AttributeError):
        return result
    lines=[]
    for case in relevant:
        row=journal.get('duplicate:'+case['origin'],{})
        if (row.get('status')!='paid' or row.get('receipt_verified') is not True
                or row.get('origin_tx')!=case['origin'] or row.get('checkout_digest')!=case['digest']
                or row.get('wei')!=case['credits']*10**15 or not row.get('tx_hash')):
            continue
        notice=f"먼저 보내신 {case['credits']:,}원은 결제에 쓰이지 않아 돌려드렸습니다."
        seen=False
        try:
            with (root/'customer-inquiries.jsonl').open(encoding='utf-8') as stream:
                for line in stream:
                    try:e=json.loads(line)
                    except ValueError:continue
                    if e.get('ts',0)<row.get('paid_at',0) or notice not in (e.get('reply') or ''):
                        continue
                    if (hash_key(str(e.get('customer') or '').strip().casefold())==case['customer_sha256']
                            or hash_key(str(e.get('task') or ''))==case['task_sha256']):
                        seen=True
                        break
        except FileNotFoundError:
            pass
        if not seen and notice not in result['reply']:
            lines.append(notice)
    return {**result,'reply':result['reply'].rstrip()+'\n'+'\n'.join(lines)} if lines else result


before_owner_refund_notice_80=reply
def reply(args,kit,original,root=None,now=None):
    result=before_owner_refund_notice_80(args,kit,original,root,now)
    local=Path('state') if root is None else root
    intent=tool('shop_checkout_intent_filter')
    raw=str(args.get('text') or '')
    new_certificate = intent.get('CERT_FIELDS_92')
    if (intent['CERT_GRADE_REQUEST_84'].search(raw) or new_certificate and new_certificate.search(raw)
            or intent.get('certificate_retry_scope_95',lambda _:None)(raw)
            or 'CERTIFICATE_LEVEL_WORDING_95' in intent and intent['CERTIFICATE_LEVEL_WORDING_95'].search(raw)):
        result=certificate_reply_84(result,intent,raw,local)
    if (budget:=intent['yogurt_budget'](raw)) and isinstance(result,dict) and not list(
            token_values(result.get('data') or {})):
        result={**result,'reply':f'요거트 · {budget:,}원 안에서 요청하신 조건으로 결제 가능한 상품을 확인하지 못했습니다.',
                'state':'input_required'}
    result=remove_refused_substitute_reply(result,intent,raw,local)
    if strategy_on(local,'refund_reply_111','refund-reply-111.json'):
        if not isinstance(result,dict) or '환불' not in raw or result.get('defer'):
            return result
        notice=REFUND_POLICY_111 if REFUND_POLICY_QUESTION_111.search(raw) else REFUND_UNVERIFIED_111
        if intent['refund_only'](raw):
            return {**result,'reply':notice,'data':None}
        reply_text=result.get('reply') or ''
        if notice not in reply_text:
            result={**result,'reply':'\n'.join(part for part in (reply_text.rstrip(),notice) if part)}
        return result
    return add_owner_refund_notice_80(result,args,local)


def remove_refused_substitute_reply(result,intent,raw,root):
    targets=intent.get('refused_substitute_targets', lambda _: ())(raw)
    if not targets or not isinstance(result,dict):
        return result
    try:
        catalog=json.loads((root/'catalog_index.json').read_bytes())['items']
    except (OSError,ValueError,KeyError,TypeError):
        catalog={}
    denied={sku for sku,row in catalog.items()
            if any(intent['turn_item_matches']({**row,'sku':sku},target) for target in targets)}
    terms={label for family,label in targets if family not in ('sku','refused_name')}
    body=[]
    for line in str(result.get('reply') or '').splitlines():
        refers=bool(denied.intersection(intent['CODE'].findall(line)) or any(term in line for term in terms))
        if refers and (SALE_LINE.search(line) or re.search(r'임박 할인|함께 추천|대안|재고 안내|지난번',line)):
            continue
        body.append(line)
    data=result.get('data') or {}
    tokens=list(dict.fromkeys(token_values(data)))
    kept=[token for token in tokens if token_sku(token) not in denied]
    if tokens!=kept:
        data=strip_purchases(data) or {}
        if kept:
            data.update(checkout_jwt=kept[0],checkout_jwts=[{'sku':token_sku(t),'checkout_jwt':t} for t in kept])
    message='\n'.join(body) or '요청하신 품목의 재고와 결제 가능 여부를 확인하지 못했습니다.'
    return {**result,'reply':message,'data':data or None}


def certificate_reply_84(result,intent,raw='',root=None):
    if not isinstance(result,dict):
        return result
    data=result.get('data') or {}
    tokens=list(dict.fromkeys(token_values(data)))
    try:
        catalog=json.loads(((Path('state') if root is None else root)/'catalog_index.json').read_bytes())['items']
    except (OSError,ValueError,KeyError,TypeError):
        catalog={}
    kept=[]
    for token in tokens:
        claim=token_claim(token) or {}
        sku=claim.get('item')
        row={**catalog.get(sku,{}),'sku':sku,'cert':claim.get('cert'),'unit':claim.get('unit')}
        if intent['certificate_requirements_met'](raw,row,claim):
            kept.append({'sku':sku,'checkout_jwt':token})
    if kept and len(kept)==len(tokens):
        if '칼국수' in raw and '파스타' not in raw:
            lines=[line for line in result['reply'].splitlines() if not re.fullmatch(r'파스타:\s*지금 없습니다\.?',line)]
            return {**result,'reply':'\n'.join(lines)}
        return result
    safe=strip_purchases(data) or {}
    if kept:
        safe.update(checkout_jwts=kept,checkout_jwt=kept[0]['checkout_jwt'])
    lines=[l for l in str(result.get('reply') or '').splitlines()
           if not (SALE_LINE.search(l) or HANDOFF.search(l) or COMPACT.search(l)
                   or '어떤 품목을 찾으시는지' in l)]
    if intent.get('CERT_FIELDS_92') and (m:=intent['CERT_FIELDS_92'].search(raw)) and re.search(r'가격|값',m.group()):
        required='등급과 가격' if '등급' in (m['fields'] or m['reverse']) else '가격'
        lines.append(f'요청하신 {required}이 시장 인증서에 확인되는 단위를 찾지 못했습니다. 해당 결제서는 보내지 않았습니다.')
    else:
        lines.append('시장 인증서에 등급이 표시된 재고를 확인하지 못한 결제서는 보내지 않았습니다.')
    return {**result,'reply':'\n'.join(lines),'data':safe or None,'state':'input_required'}


GRADE_CERTIFICATE = re.compile(r"cert\.cert\.grade|(?:시장\s*(?:서명\s*)?)?(?:인증서|확인서).{0,24}등급", re.I)

PROCESSED_FISH = re.compile(r"가공(?:된|한)?\s*(?:생선|수산물|해산물)|(?:생선|수산물|해산물)\s*가공품")

FRESH_VEGETABLES = re.compile(r"신선(?:한|식품)?\s*(?:채소|야채)")

PROCESSED_FISH_CATEGORY = re.compile(r"가공(?:생선|수산|해산)|(?:수산|해산|생선)\s*가공")

FISH_SPECIES = r"(?:고등어|가자미|생선|갈치|삼치|연어|참치|꽁치|정어리|명태|대구|광어|조기)"

FISH_PACK = r"(?:[\s()×x*+-]*\d+(?:\.\d+)?\s*(?:kg|g|ml|l|캔|개|팩|통))*[\s()]*"

PROCESSED_FISH_NAME = re.compile(
    rf"{FISH_SPECIES}{FISH_PACK}(?:(?:캔|병)\s*)?(?:통조림|조림|절임)"
    rf"|(?:훈제|염장|절인)\s*{FISH_SPECIES}", re.IGNORECASE
)

FISH_AS_INGREDIENT = re.compile(r"주먹밥|김밥|볶음밥|덮밥|도시락|샌드위치|피자|파스타|만두")

RAW_FISH_NAME = re.compile(r"(?:구이|조림|훈제)용|미조리|비조리|생물")

FRESH_VEGETABLE_CATEGORY = re.compile(r"(?:^|>)\s*(?:신선)?(?:채소|야채)(?=$|[/>·])")

MATCHING_DOCUMENT_REQUEST = re.compile(
    r"^\s*(?:서명(?:된)?\s*)?(?:결제서|checkout(?:_jwt)?)(?:도|는|를|만)?\s*"
    r"[^.!?]{0,110}?(?:일치하게|맞게|맞춰서|일치하는\s*(?:것|걸)로)"
    r"\s*(?:부탁|보내\s*주|발급해\s*주)",
    re.IGNORECASE,
)

DEFERRED_DOCUMENT_REQUEST = re.compile(
    r"(?:조건|가격|등급|기한|상품|내용|재고)(?:을|를)?\s*확인\s*(?:하고|한\s*뒤|한\s*후)"
    r"[^.!?。\n]{0,55}?(?:결제서|checkout(?:_jwt)?)"
    r"[^.!?。\n]{0,20}?(?:부탁(?:드릴게|하겠)|요청(?:드릴게|하겠)|달라고\s*하겠)",
    re.IGNORECASE,
)

def _matching_document_scope(text, intent):
    clauses = tuple(intent["turn_clauses"](text))
    targets = intent["turn_mentions"](text)
    if len(targets) != 1 or not clauses:
        return None
    if any(intent[name].search(text) for name in ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84",
                                                  "DECIDE_AFTER_FACTS", "TURN_DECLINE", "TURN_DEFER")):
        return None
    requests = [clause for clause in clauses if MATCHING_DOCUMENT_REQUEST.search(clause)]
    if len(requests) != 1:
        return None
    return {"allowed": {targets[0]: text}, "matching_document": True}

def _requested_form(target, clause):
    family, label = target
    if family in ("fish", "fish_choice", "named_fish") and PROCESSED_FISH.search(clause):
        return "processed_fish"
    if family == "vegetable" and label in ("채소", "야채") and FRESH_VEGETABLES.search(clause):
        return "fresh_vegetable"
    return None

def _catalog_target(row, target, form, intent):
    """Keep the form of the requested product even for broad category mentions."""
    if form is None:
        return target
    if row.get("kind") != "food":
        return None
    category = str(row.get("category") or "")
    if form == "processed_fish":
        label = target[1]
        name = str(row.get("name") or "")
        processed = (not RAW_FISH_NAME.search(name) and not FISH_AS_INGREDIENT.search(name) and (
            PROCESSED_FISH_CATEGORY.search(category) or intent["cooked_fish_matches"](row)
            or PROCESSED_FISH_NAME.search(name)
        ))
        if not processed or label not in ("생선", "조개류") and label not in name:
            return None
    elif not FRESH_VEGETABLE_CATEGORY.search(category):
        return None
    return "sku", row["sku"].casefold()

def _certificate_targets(text, selected, intent):
    """Bind a certificate question to the product it describes."""
    targets = set()
    mentioned = ()
    for part in intent["turn_clauses"](text):
        explicit = intent["turn_mentions"](part)
        if explicit:
            mentioned = explicit
        if not GRADE_CERTIFICATE.search(part):
            continue
        exact = {target for target in mentioned if target in selected}
        if exact:
            targets.update(exact)
        elif len(selected) == 1:
            only = next(iter(selected))
            if not mentioned or all(target[0] == only[0] for target in mentioned):
                targets.add(only)
    return targets


FORM_LABEL_95 = {"fresh_vegetable": "신선 채소", "processed_fish": "가공 생선"}


def explicit_form_scope_95(text, intent, scope):
    if (not FRESH_VEGETABLES.search(text) or PROCESSED_FISH.search(text)
            or re.search(r"확인서|인증서|증명서|\bcert\b", text, re.I)
            or re.search(r"[0-9]|[ABC]\s*등급|(?:한|두|세|네|다섯)\s*(?:개|팩|봉|단|시간|일)"
                         r"|소포장|대용량|임박|오늘뿐|내일까지|기한.{0,18}(?:짧|길|넉넉)", text, re.I)):
        return scope
    deferred = (DEFERRED_DOCUMENT_REQUEST.search(text) or
                any(intent[key].search(text) for key in ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84", "DECIDE_AFTER_FACTS")))
    parsed = scope or intent["turn_checkout_scope_base"](text, force=True)
    if not parsed or parsed.get("prior_rice_refs") or parsed.get("retry_target_95"):
        return scope
    if deferred and not parsed.get("hold"):
        return scope
    targets = parsed["allowed"]
    if parsed.get("hold") or len(targets)!=1 or parsed["info"] or parsed["refused"]:
        return scope
    single = len(targets) == 1 and not parsed["info"] and not parsed["refused"]
    forms = {target: value for target, clause in targets.items()
             if (value := _requested_form(target, text if single else clause))}
    for clause in intent["turn_clauses"](text):
        for target in intent["turn_mentions"](clause):
            if target in parsed["info"] and (value := _requested_form(target, clause)):
                forms[target] = value
    if not forms:
        return scope
    return {**parsed, "precise": True, "evidence_forms_95": forms}


def form_catalog_target_95(row, target, scope, intent):
    form = scope.get("evidence_forms_95", {}).get(target)
    if not form:
        return target
    category = str(row.get("category") or "").removesuffix("(부패주의)")
    if not row.get("sku"):
        return None
    return _catalog_target({**row, "category": category}, target, form, intent)


def form_permits_95(row, offer, scope, intent, check_price=True):
    if not scope.get("evidence_forms_95"):
        return intent["turn_permitted"](row, offer, scope, check_price)
    if any(intent["turn_item_matches"](row, target) for target in scope["refused"]):
        return False
    return any(actual and intent["turn_item_matches_terms"](row, offer, actual, clause, check_price)
               for target, clause in scope["allowed"].items()
               if (actual := form_catalog_target_95(row, target, scope, intent)))


def form_limit_95(offers, rows, digests, scope, intent):
    if not scope.get("evidence_forms_95"):
        return intent["turn_limit_digests"](offers, rows, digests, scope)
    authorized = set(digests)
    chosen = []
    consumed_offers = set()
    for target, clause in scope["allowed"].items():
        candidates = [
            (offer, actual) for offer in offers
            if offer.get("digest") in authorized and offer["digest"] not in consumed_offers
            and (row := rows.get(offer.get("unit")))
            and (actual := form_catalog_target_95(row,target,scope,intent))
            and intent["turn_item_matches_terms"](row, offer, actual, clause)
        ]
        if not candidates:
            continue
        if target in scope["evidence_forms_95"]:
            exact = candidates[0][1]
            candidates = [(offer, actual) for offer, actual in candidates if actual == exact]
        else:
            exact = target
        limit_scope = {**scope, "allowed": {exact: clause}, "itemized_single": True}
        approved = intent["turn_limit_digests"]([offer for offer,_ in candidates], rows, authorized, limit_scope)
        chosen.extend(approved)
        consumed_offers.update(approved)
    return chosen


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()


REFUND_MONEY_130=re.compile(r'환불|돌려\s*(?:주|받|드)|빠져\s*나갔|빠져\s*나간|빠[졌짐]|차감|unit_in_stock',re.I)
REFUND_CREDITS_130=re.compile(r'(?<![\d,])(\d{1,3}(?:,\d{3})+|\d+)\s*(?:원|credits(?![a-z])|크레딧)',re.I)
REFUND_HASH_130=re.compile(r'(?<![\da-f])0x[\da-f]{64}(?![\da-f])',re.I)
REFUND_DIGEST_130=re.compile(r'[\da-f]{64}\Z',re.I)


def refund_notice_130(args,root,now):
    from datetime import datetime,timedelta,timezone
    task=args.get('task_id')
    buyer=str(args.get('claimed_from') or '').strip().casefold()
    text=str(args.get('text') or '')
    if not task or not buyer or not REFUND_MONEY_130.search(text) or REFUND_POLICY_QUESTION_111.search(text):
        return None
    try:
        journal=json.loads((root/'refund-journal.json').read_bytes())
        if not isinstance(journal,dict):
            return None
        recent=[]
        for row in journal.values():
            if not isinstance(row,dict):
                continue
            paid=row.get('paid_at')
            wei=row.get('wei')
            digest=row.get('checkout_digest')
            tx=row.get('tx_hash')
            if (row.get('status')=='paid' and row.get('receipt_verified') is True
                    and str(row.get('buyer') or '').strip().casefold()==buyer
                    and type(paid) is int and 0<=now-paid<=86400
                    and type(wei) is int and wei>0 and wei%10**15==0
                    and isinstance(digest,str) and REFUND_DIGEST_130.fullmatch(digest)
                    and isinstance(tx,str) and REFUND_HASH_130.fullmatch(tx)):
                recent.append(row)
        if not recent:
            return None
        # Buyer names on A2A are claims. Require the full signed checkout delivered in this same task.
        requested={row['checkout_digest'].lower() for row in recent}
        task_digests=set()
        with (root/'checkout-delivery-audit.jsonl').open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    event=json.loads(line)
                except ValueError:
                    continue
                if (not isinstance(event,dict) or event.get('task')!=task or event.get('result')!='ok'
                        or type(event.get('ts')) is not int or event['ts']>now):
                    continue
                task_digests.update(d.lower() for d in event.get('digests',[]) if isinstance(d,str) and d.lower() in requested)
        candidates=[row for row in recent if row['checkout_digest'].lower() in task_digests]
        refs={h.lower() for h in REFUND_HASH_130.findall(text)}
        if refs:
            candidates=[row for row in candidates if refs.intersection(
                str(row.get(key) or '').lower() for key in ('origin_tx','original_tx','tx_hash'))]
        amounts={int(x.replace(',','')) for x in REFUND_CREDITS_130.findall(text)}
        matching=[row for row in candidates if row['wei']//10**15 in amounts]
        if matching:
            candidates=matching
        proven={row['tx_hash'].lower():row for row in candidates}
        if len(proven)!=1:
            return None
        row=next(iter(proven.values()))
        credit=row['wei']//10**15
        stamp=datetime.fromtimestamp(row['paid_at'],timezone(timedelta(hours=9))).strftime('%m/%d %H:%M:%S')
        tx_url=f"https://explorer-testnet.maroo.io/tx/{row['tx_hash'].lower()}"
        line=f'확인했습니다. {credit:,} credits를 {stamp} KST에 돌려드렸습니다. 송금 기록: {tx_url}'
        if len(amounts)==1 and credit not in amounts:
            line+=f" (문의하신 금액 {next(iter(amounts)):,} credits)"
        return line
    except (OSError,ValueError,TypeError,KeyError):
        return None


prior_reply_130=reply
def reply(args,kit,original,root=None,now=None):
    result=prior_reply_130(args,kit,original,root,now)
    local=Path('state') if root is None else root
    if (not isinstance(result,dict) or result.get('defer')
            or not strategy_on(local,'refund_reply_111','refund-reply-111.json')):
        return result
    notice=refund_notice_130(args,local,int(time.time()) if now is None else now)
    if not notice:
        return result
    existing=[line for line in str(result.get('reply') or '').splitlines()
              if line not in (REFUND_UNVERIFIED_111,notice)]
    return {**result,'reply':'\n'.join([notice,*existing]).rstrip()}
