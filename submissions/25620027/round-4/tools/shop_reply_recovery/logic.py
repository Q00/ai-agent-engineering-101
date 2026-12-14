import re,runpy,time
from pathlib import Path

import httpx

PRICE_RELAX_AT=1795586400
GRADE=re.compile(r'(?<![a-zA-Z])([ABC])\s*등급',re.I)
STRICT=re.compile(r'([ABC])\s*등급\s*(?:만|이하)|([ABC])\s*등급[^.!?]{0,10}아니면',re.I)
MAXIMUM=re.compile(r'([0-9][\d,]*)\s*(?:원|credits|크레딧)\s*(?:이하|까지|초과하지)|(?:예산|최대|상한)\s*([0-9][\d,]*)\s*(?:원|credits|크레딧)',re.I)
NAME_RULES=(('실큰두부',r'실큰\s*두부'),('유정란',r'유정란|한계란'),('자반고등어',r'자반\s*고등어'))
ROOT=Path('state')

_POLICY=runpy.run_path('tools/shop_night_checkout_policy/logic.py')
ASKED_AMOUNT=_POLICY['ASKED_AMOUNT']
clean_customer_lines=_POLICY['clean_customer_lines']
current_request=_POLICY['current_request']
preview_only=_POLICY['preview_only']
recover_eligible=_POLICY['recover_eligible']


def module(name):
    return runpy.run_path('tools/'+name+'/logic.py')

def constrain_price(q,row,fees,now):
    if q.get('grade_eligible',True) or now<PRICE_RELAX_AT:
        return q
    # Emergency relaxation removes the relative grade band for this unit alone.
    # Keep the actual cost, allocated supply gas, fee floor and retail ceiling.
    amount=q.get('cost_with_supply_gas')
    if type(amount) is not int or amount<row['cost']:
        amount=row['cost']+205
    margin=104 if row.get('kind')!='food' and row['grade']=='B' else 102
    bps=fees['market_fee_bps']
    if not 0<=bps<10000:return q
    principal=(amount*margin+99)//100+fees['network_fee_credits']
    floor=(principal*10000+9999-bps)//(10000-bps)
    ceiling=row['list_price']
    owner_cap=q.get('owner_ceiling')
    if type(owner_cap) is int and owner_cap>0:
        ceiling=min(ceiling,owner_cap)
    if not 0<floor<=ceiling:return q
    proposed=q.get('owner_requested')
    if type(proposed) is not int:
        proposed=ceiling*{'A':78,'B':68,'C':45}[row['grade']]//100
    return {**q,'price':max(floor,min(ceiling,proposed)),'floor':floor,'grade_floor':floor,
            'grade_ceiling':ceiling,'grade_eligible':True,'reference':'emergency_relative_grade_relaxed'}

def subject(text,scope,policy):
    names=scope.get('named_skus') or []
    if names:return [[sku] for sku in names]
    groups=[sorted(set(skus)) for skus in (scope.get('groups') or {}).values() if skus]
    codes={m[0].casefold() for m in policy['SKU'].finditer(text)}
    return [[sku] for sku in scope.get('scope_skus',[]) if sku.casefold() in codes] if codes else groups

def available_rows(rows,text,groups,now):
    items={s for group in groups for s in group}
    near=re.search(r'기한\s*임박.{0,18}(?:사지|안\s*사|제외|말고)',text)
    out=[r for r in rows if r.get('sku') in items and r.get('grade') in ('A','B','C')
         and r.get('status','stock')=='stock' and (r.get('expires_at') or now+99999)>now+(21600 if near else 1800)]
    if re.search(r'멸균\s*두부.{0,10}(?:필요\s*없|제외|말고|안\s*사)',text):
        out=[r for r in out if '두부' not in r.get('name','') or not re.search(r'멸균|실큰',r['name'])]
    for label,pattern in NAME_RULES:
        if not re.search(pattern,text):continue
        named=[r for r in out if re.search(pattern,r.get('name',''))]
        if named:
            narrowed={r['sku'] for r in named}
            groups=[sorted(narrowed.intersection(group)) or group for group in groups]
            items={s for group in groups for s in group}
            out=[r for r in out if r['sku'] in items]
    return out,groups

def reply(args,kit,now,fetch,root,mods):
    policy,fulfill,pricing,match,bargain=mods
    text=str(args.get('text') or '')[:1500]
    if preview_only(text):return {}
    scope=args.get('scope') or {}
    groups=subject(text,scope,policy)
    if not groups:return {}
    stock,groups=available_rows(fetch('/api/inventory')['units'],text,groups,now)
    if not stock:return {}
    count=current_request(match,text,now)
    req={'text':text,'scope':{'groups':groups},'qty':count.get('qty') or 1}
    for k in ('need_hours','deadline'):
        if count.get(k) is not None:req[k]=count[k]
    cap=MAXIMUM.search(text)
    if cap:req['budget']=int((cap[1] or cap[2]).replace(',',''))
    elif exact:=ASKED_AMOUNT.search(text):req['budget']=int(exact[1].replace(',',''))
    requested=GRADE.search(text)
    if requested:req['grade']=requested[1].upper()
    original=pricing['price']
    def quote(row,book,fees,previous,agent):
        result=original(row,book,fees,previous,agent)
        return constrain_price(result,row,fees,now) if args.get('relax') else result
    def make(request):
        return fulfill['issue'](kit,args['task_id'],request,stock,{},None,now,root,fetch,policy,quote,bargain['decide'])
    first=make(req)
    data=first.get('data') or {}
    if args.get('relax'):
        first=recover_eligible(first,kit,args['task_id'],req,stock,root,now,fetch,policy,
                               quote,bargain['decide'],fulfill,original)
        data=first.get('data') or {}
    if not data.get('checkout_jwts') and requested and not STRICT.search(text):
        preferred=requested[1].upper()
        alternatives=[r for r in stock if r['grade']!=preferred and
                      (r['grade']!='C' or preferred=='C')]
        if alternatives:
            eligible={r['sku'] for r in alternatives}
            other=[g for group in groups if (g:=sorted(eligible.intersection(group)))]
            # Remove the unaccepted historical offer and grade from fallback pricing.
            clean=policy['SKU'].sub('',GRADE.sub('',text))
            clean=re.sub(r'\d[\d,]*\s*(?:원|credits|크레딧)','',clean,flags=re.I)
            fallback={**req,'scope':{'groups':other},'text':clean}
            fallback.pop('grade',None)
            revised=fulfill['issue'](kit,args['task_id'],fallback,alternatives,{},None,now,root,fetch,policy,quote,bargain['decide'])
            if revised.get('data',{}).get('checkout_jwts'):
                ready=any(r['grade']==preferred for r in stock)
                notice=(f'{preferred}등급은 지금 요청하신 조건으로 판매하기 어렵습니다.' if ready
                        else f'{preferred}등급은 현재 품절입니다.')
                first={**revised,'lines':[notice,*revised['lines']]}
    lines=clean_customer_lines(first.get('lines') or [])
    return {'reply':'\n'.join(lines),'state':'input_required','data':first.get('data') or {}} if lines else {}

def run(args,kit):
    names=('shop_checkout_pricing','shop_fulfill','shop_quote','shop_match','shop_bargain')
    now=int(time.time())
    with httpx.Client(base_url=kit.market,timeout=3,follow_redirects=False,trust_env=False) as c:
        def fetch(path):
            auth={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            response=c.get(path,headers=auth);response.raise_for_status();return response.json()
        with (ROOT/'checkout-reservations.lock').open('a') as lock:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX)
            return reply(args,kit,now,fetch,ROOT,[module(s) for s in names])
