import base64,json,re,runpy
from datetime import datetime,timedelta,timezone

EGG='Gab7c8b3d'
UNBOUNDED_PRICE=10**15
KST=timezone(timedelta(hours=9))
EGG_RE=re.compile(r'Gab7c8b3d|계란|달걀|유정란|한계란',re.I)
NOT_EGG=re.compile(r'(?:계란|달걀|유정란|Gab7c8b3d)\s*(?:은|는|이|가|을|를)?\s*(?:말고|필요\s*없|이미\s*(?:샀|구매)|제외)',re.I)
AB_ONLY=re.compile(r'(?:A\s*[·ㆍ/또는와과]*\s*B|[AB])\s*(?:등급)?\s*(?:만|이상)|C\s*등급.{0,10}(?:제외|안\s*(?:사|살|받)|사지\s*않|말고)',re.I)
C_BUY=re.compile(r'C\s*(?:등급)?(?:은|는|도|으로|로)?\s*(?:괜찮|좋아|주세|사겠|살게|구매하겠|결제할|결제서|주문하겠)',re.I)
SOON=re.compile(r'(오늘|내일)[^.!?。\n]{0,28}(?:먹|먹을|식사)')
PRICE_QUESTION=re.compile(r'있나요|가능할까요|무슨|어떤 등급')
DECLINE_C=re.compile(r'C\s*(?:등급)?.{0,12}(?:필요\s*없|사지\s*않|안\s*살|제외|말고)',re.I)


def wanted(text):
    return bool(EGG_RE.search(text) and not NOT_EGG.search(text))


def history_text(history):
    return [str(x.get('them') or '') for x in (history or []) if isinstance(x,dict)]


def explicit_c(text):
    return bool(C_BUY.search(text) and not DECLINE_C.search(text) and
                not (PRICE_QUESTION.search(text) and not re.search(r'주세|결제서|사겠|살게',text)))


def may_issue(row,text,history,now):
    if row.get('sku')!=EGG or row.get('grade')!='C':return True
    expiry=row.get('expires_at')
    if type(expiry) not in (int,float) or expiry<=now+1800 or DECLINE_C.search(text):return False
    if explicit_c(text):
        return not AB_ONLY.search(text)
    if any(AB_ONLY.search(t) for t in [text,*history_text(history)]):return False
    matches=list(SOON.finditer(text))
    if not matches:return False
    local=datetime.fromtimestamp(now,KST)
    day=1+int(any(m[1]=='내일' for m in matches))
    end=(local.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=day)).timestamp()
    return expiry>=end


def ticket_info(token):
    try:
        body=token.split('.')[1]
        return json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
    except (ValueError,IndexError,TypeError,AttributeError):return {}


def price_text(quotes):
    values=[q.get('price') for q in quotes]
    usable=[value for value in values if type(value) is int and 0<value<UNBOUNDED_PRICE]
    if not usable:
        return '판매가 확인 중'
    low,high=min(usable),max(usable)
    if len(usable)<len(values) or low==high:
        return f'{low:,}원'
    return f'{low:,}~{high:,}원'


def adjust(result,args,get,root,now):
    text=str(args.get('text') or '')
    if not wanted(text) or not isinstance(result,dict):return result
    inv=get('/api/inventory')['units']
    eggs=[u for u in inv if u.get('sku')==EGG and u.get('status','stock')=='stock'
          and type(u.get('expires_at')) in (int,float) and u['expires_at']>now]
    ab=any(u['grade'] in ('A','B') for u in eggs)
    if ab and not any(u['grade']=='C' for u in eggs):return result
    c=[u for u in eggs if u['grade']=='C']
    if not c:return result
    data=result.get('data') or {}
    if not isinstance(data,dict):return result
    candidates=data.get('checkout_jwts') or []
    if not candidates and data.get('checkout_jwt'):candidates=[{'checkout_jwt':data['checkout_jwt']}]
    denied=[];kept=[]
    for o in candidates:
        obj=o if isinstance(o,dict) else {'checkout_jwt':o}
        claim=ticket_info(obj.get('checkout_jwt'))
        sku=claim.get('item') or obj.get('sku')
        unit=claim.get('unit') or obj.get('unit')
        row=next((v for v in c if v['unit']==unit),None)
        if sku==EGG and (row or claim.get('claim')=='C') and (
           not row or ab and not explicit_c(text) or not may_issue(row,text,args.get('history'),now)):
            denied.append(unit)
        else:kept.append(o)
    if denied:
        data={k:v for k,v in data.items() if k not in ('checkout_jwt','checkout_jwts','quote','confirmed_grade')}
        if kept:data['checkout_jwts']=kept
    if ab:
        if not denied:return result
        reply='\n'.join(line for line in str(result.get('reply') or '').splitlines()
                        if not (EGG_RE.search(line) and 'C등급' in line))
        return {**result,'data':data or None,'reply':reply.strip() or '계란 A·B등급 재고를 먼저 확인했습니다.'}
    qualified=[u for u in c if u['expires_at']>now]
    if not qualified:return {**result,'data':data}
    chain=get('/api/chain')
    quote=runpy.run_path('tools/shop_quote/logic.py')['price']
    fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    try:book=json.loads((root/'prices.json').read_bytes())
    except FileNotFoundError:book={}
    price=price_text([quote(u,book,fees,None,True) for u in qualified])
    minutes=int((min(u['expires_at'] for u in qualified)-now)//60)
    expiry=f'{minutes//1440}일 {minutes//60%24}시간' if minutes>=1440 else f'{minutes//60}시간 {minutes%60}분'
    line=f'계란 C등급 {len(qualified)}판, {price}, 남은 기한 {expiry}.'
    previous=str(result.get('reply') or '')
    kept_lines=[]
    for current in previous.splitlines():
        if EGG_RE.search(current) or not kept and ('결제서' in current or 'checkout' in current):continue
        if current.strip() and 'C등급' not in current:kept_lines.append(current)
    is_basket=any((o.get('sku') if isinstance(o,dict) else None) not in (None,EGG) for o in kept)
    answer='\n'.join([line,*kept_lines]) if is_basket else line
    return {**result,'data':data or None,'reply':answer,'defer':False,'state':'input_required'}


def run(args,kit):
    return {'egg_c_requires_opt_in_or_meal_horizon':True}
