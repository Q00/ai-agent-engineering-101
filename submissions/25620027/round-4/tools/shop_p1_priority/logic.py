import json,re

UNAVAILABLE=re.compile(r'결제\s*가능\s*단위.{0,15}(?:없|않)|결제할\s*수\s*있는\s*단위.{0,12}없|(?:살|구매할)\s*수\s*(?:없|없음)|구매(?:가|는)?\s*불가|결제\s*불가|(?:품절|(?:지금|현재)\s*없습니다)')
CODE=re.compile(r'(?<![A-Za-z0-9_])G[0-9a-f]{8}(?![A-Za-z0-9_])',re.I)
PREVIEW_ONLY=re.compile(r'(?:구매|결제)\s*(?:동의|승인|확정)(?:\s*하기)?\s*전[^.!?\n]{0,45}(?:발급하지\s*말|보내지\s*말|필요\s*없)|(?:결제서|checkout(?:_jwt)?).{0,25}(?:발급하지\s*말|보내지\s*말|필요\s*없)|가격만\s*(?:알려|확인)',re.I)
WAITING='지금은 다른 손님 결제 대기 중입니다.'

def ticket_skus(data):
    if not isinstance(data,dict):
        return set()
    result={x['sku'] for x in data.get('checkout_jwts',[]) if isinstance(x,dict)
            and isinstance(x.get('sku'),str) and isinstance(x.get('checkout_jwt'),str) and x['checkout_jwt']}
    quote=data.get('quote')
    if data.get('checkout_jwt') and isinstance(quote,dict) and isinstance(quote.get('sku'),str):
        result.add(quote['sku'])
    return result

def clean_contradictions(answer,root,catalog=None):
    if not isinstance(answer,dict) or not isinstance(answer.get('reply'),str):
        return answer
    data=answer.get('data')
    paid=ticket_skus(data)
    if not paid or not UNAVAILABLE.search(answer['reply']):
        return answer
    paid_fold={sku.casefold() for sku in paid}
    if catalog is None:
        try:catalog=json.loads((root/'catalog_index.json').read_bytes()).get('items',{})
        except (OSError,ValueError,AttributeError):catalog={}
    if not isinstance(catalog,dict):
        catalog={}
    def line_sku(line):
        codes={x[0].casefold() for x in CODE.finditer(line)}
        label=line.partition(':')[0].strip()
        if not codes and label!=line.strip() and label:
            for key,item in catalog.items():
                if isinstance(item,dict):
                    name=item.get('name')
                    if isinstance(name,str) and label in name:
                        codes.add(key.casefold())
        return codes
    unavailable_labels={str(row.get('sku') or '').strip().casefold()
                        for row in data.get('inventory_checks',[])
                        if isinstance(row,dict) and row.get('reason') in ('stockout','conditions','reserved')}
    lines=[]
    for line in answer['reply'].splitlines():
        if UNAVAILABLE.search(line):
            codes=line_sku(line)
            label,separator,_=line.partition(':')
            item_absence=bool(separator and label.strip().casefold() in unavailable_labels)
            if (not codes and not item_absence) or codes&paid_fold:
                # Keep a factual price row even if an old tail was glued to that row.
                clean=re.split(r'(?<=[.!?。])\s+|\s+(?=(?:다만|하지만|결제\s*가능\s*단위|요청하신\s*조건))',line)
                line=' '.join(part for part in clean if not UNAVAILABLE.search(part))
                if not line:
                    continue
        lines.append(line)
    audited=[v for v in data.get('inventory_checks',[]) if not isinstance(v,dict)
             or str(v.get('sku','')).casefold() not in paid_fold]
    return {**answer,'reply':'\n'.join(lines),'data':{**data,'inventory_checks':audited}}

def retry_named(task,text,request,fixed,selected,rows,policy,issue,root,now,holds=None):
    if not fixed or PREVIEW_ONLY.search(text):
        return None
    named=set(fixed)&set(selected)
    if not named:
        return None
    if holds is None:
        try:holds=json.loads((root/'checkout-reservations.json').read_bytes())
        except (OSError,ValueError):holds={}
    if not isinstance(holds,dict):holds={}
    strict=policy['STRICT'].search(text)
    eligible=[u for u in rows if u['sku'] in named and policy['allowed'](u,request,now)
              and isinstance(u.get('cert'),dict) and u['cert']
              and (not strict or u['cert'].get('cert',{}).get('grade') is not None)]
    def held(u):
        row=holds.get(u['unit'])
        return isinstance(row,dict) and row.get('task')!=task and row.get('until',0)>now
    open_rows=[u for u in eligible if not held(u)]
    if not open_rows:
        return {'reserved':sorted({u['sku'] for u in eligible})} if eligible else None
    active={(row['sku'],row['grade']) for row in open_rows}
    # Reuse the current grade rule. With no requested grade, try the best open grade of this named SKU.
    preferred=request.get('grade')
    choice=min(active,key=lambda row:(row[1]!=preferred,row[1],row[0]))
    sku,grade=choice
    picked=[row for row in open_rows if (row['sku'],row['grade'])==choice]
    revised={**request,'scope':{'groups':[[sku]]},'trusted_groups':True,'qty':1,'grade':grade}
    return issue(revised,picked)



def finish_named(result,task,text,request,fixed,selected,live,policy,issue,root,now,fetch,kit,quote,bargain):
    data=result.get('data') or {}
    reserved=[]
    if not ticket_skus(data):
        def exact_issue(revised,picked):
            # Keep full inventory for reservation pruning and restrict only selection.
            ids={u['unit'] for u in picked}
            def checked(unit,req,stamp):
                return unit['unit'] in ids and policy['allowed'](unit,req,stamp)
            return issue(kit,task,revised,picked,{},None,now,root,fetch,
                         {**policy,'allowed':checked},quote,bargain)
        recheck=retry_named(task,text,request,fixed,selected,live,policy,exact_issue,root,now)
        if isinstance(recheck,dict):
            reserved=recheck.get('reserved',[])
            if ticket_skus(recheck.get('data')):
                result=recheck
                data=result['data']
    priced_holds={row.get('sku') for row in data.get('inventory_checks',[])
                  if isinstance(row,dict) and row.get('reason')=='reserved'}
    reserved=[sku for sku in reserved if sku in priced_holds]
    if reserved:
        minutes=(data.get('wait_minutes') or {})
        known=[minutes[sku] for sku in reserved if sku in minutes]
        reply=f'다른 손님 결제 대기 중입니다. 현재 보류는 약 {min(known)}분 뒤 끝납니다.' if known else WAITING
        return result, {'reply':reply,'data':{'inventory_checks':[{'sku':sku,'reason':'reserved'} for sku in reserved]},
                'state':'input_required'}
    return result,None

def priority_fixture():
    sku='G5c96ee78'
    egg='Gab7c8b3d'
    body={'reply':f'실큰두부 ({sku}) B등급 3,766원\n{sku}: 결제 가능 단위가 없습니다.\n{egg}: 지금 없습니다.',
          'data':{'checkout_jwts':[{'sku':sku,'checkout_jwt':'isolated-ticket'}],
                  'inventory_checks':[{'sku':sku,'reason':'conditions'},{'sku':egg,'reason':'stockout'}]}}
    cleaned=clean_contradictions(body,None,{})
    rows=[{'sku':sku,'grade':g,'unit':unit,'cert':{'cert':{'grade':g}}}
          for g,unit in [('B','b-held'),('B','b-open'),('A','a-open')]]
    holds={'b-held':{'task':'other','until':200}}
    policy={'STRICT':re.compile('엄격'), 'allowed':lambda row,request,_:row['grade']==request['grade']}
    fake=lambda req,picked:{'issued':picked[0]['unit']} if req['qty']==1 and req['grade']=='B' else {}
    bound=lambda text,leases:retry_named('task-a',text,{'grade':'B'}, {sku},{sku},rows,policy,fake,None,100,leases)
    chosen=bound('두부 B등급 있습니까?',holds)
    busy=bound('두부 B등급 있습니까?',{**holds,'b-open':{'task':'other','until':200}})
    no_checkout=bound('두부 결제서 발급하지 말아 주세요.',{})
    return {'clean':'결제 가능 단위' not in cleaned['reply'], 'kept_other':egg in cleaned['reply'],
            'issued':chosen and chosen.get('issued'),'busy':busy and busy.get('reserved'),'preview':bool(no_checkout)}


def run(args,kit):
    if args.get('op')=='p1_priority_fixture' and kit.testing:
        return priority_fixture()
    return {'mode':'checkout response and named-stock guard'}
