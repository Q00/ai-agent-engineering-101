import base64,fcntl,hashlib,json,re,runpy,sys,time
import httpx
from pathlib import Path

FRIDGE_SKU='G4e4eabdb'
FRIDGE_PRICE=449000
FRIDGE_TARGETS=frozenset(('4e6c07a8ee70e6f2ba856fe9f2badd8913ff0716e1188274d828cab6c33b1403', 'cf00dc5c3c0ebb0cbb29e75630a790d2a71ad556c63c8b0004605bd895fced9b', 'ad1b64cd455e99e2b8c0902ba25eb30947bf123f3baf30ca05dbfd065e32fb64', 'e5abb32011f25a5d6be1c3338eda99c8de2ea43ff675058dd30eeac1a7b14493', '77f0fb13bb28d41be5ff8b4c813194c7c54af40a7fd21295f979e1698b397b97', 'c4193888a84f311043fa377ed135cc8f9013c46613711f2299f6d0d551a213e9', 'b746f8c4f97708625131c3434fe3b246b667eb22c02806617c1a59329385ea19', '9a070c70e193d6fd4260aaee2372c9e050c1439eb072efb48acddcef40dc3c68'))
FRIDGE_TEXT=re.compile(r'냉장고|RT31[\s-]*CG5624[\s-]*S9|G4e4eabdb',re.I)
FRIDGE_BUY=re.compile(r'(?:결제서|체크아웃|checkout(?:_jwt)?).{0,32}(?:부탁|주세요|주이소|발급해|보내\s*주|확인해)|(?:구매|결제)(?:할게|하겠|하고\s*싶)|(?:사겠|살게)',re.I)
FRIDGE_SUPPORT=re.compile(r'환불|반품|미수령|배송\s*(?:사고|지연)|결제\s*(?:실패|거절)|서명\s*(?:오류|실패|불일치)')
WARRANTY_DECLINE=re.compile(r'(?:보증.{0,55}(?:포기|안\s*사|안\s*살|사지\s*않|구매.{0,6}(?:어렵|보류|취소)|결제.{0,6}(?:어렵|보류|취소))|(?:포기|안\s*사|안\s*살).{0,22}보증)')


def fridge_requested(text,guards):
    preview,no_doc,decline=guards
    if not FRIDGE_TEXT.search(text) or preview.search(text) or no_doc.search(text):
        return False
    parts=re.split(r'[.!?。\n]',text)
    past_other=re.compile(r'(?:전에|이전에|지난번).{0,15}다른\s*(?:가게|판매자)')
    purchase=[part for part in parts if not past_other.search(part)]
    direct=' '.join(purchase)
    return not (FRIDGE_SUPPORT.search(direct) or decline.search(direct) or WARRANTY_DECLINE.search(direct))


def checkout_requested(text):
    return bool(FRIDGE_BUY.search(text))


def fridge_preview(args,kit,root,now):
    if not FRIDGE_TEXT.search(str(args.get('text') or '')) or checkout_requested(str(args.get('text') or '')):
        return None
    if FRIDGE_SUPPORT.search(str(args.get('text') or '')) or WARRANTY_DECLINE.search(str(args.get('text') or '')):
        return None
    try:
        with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as c:
            ready=fridge_stock(c,kit,root,now)
    except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError):
        return {'reply':'냉장고 재고를 확인하지 못했습니다.','state':'input_required'}
    if not ready:
        return {'reply':'삼성 RT31CG5624S9 냉장고는 지금 판매 가능한 재고가 없습니다.','state':'input_required'}
    return {'reply':"삼성 일반형 냉장고 RT31CG5624S9 298L · B등급 · 449,000원 · 1대. 상품명에 ‘삼성무료설치’로 표시돼 있습니다.",
            'state':'input_required'}


def fridge_checkout_copy(result,task):
    if not isinstance(result,dict) or not isinstance(result.get('data'),dict):
        return result
    data=result['data']
    raw=data.get('checkout_jwts') or []
    tokens=[data.get('checkout_jwt'),*(r.get('checkout_jwt') if isinstance(r,dict) else r for r in raw)]
    tokens=list(dict.fromkeys(t for t in tokens if isinstance(t,str)))
    if len(tokens)!=1:
        return result
    try:
        encoded=tokens[0].split('.')[1]
        payload=json.loads(base64.urlsafe_b64decode(encoded+'='*(-len(encoded)%4)))
        warranty=payload.get('warranty_hours')
        if ((payload.get('item'),payload.get('claim'),payload.get('price'))!=(FRIDGE_SKU,'B',FRIDGE_PRICE)
                or payload.get('task')!=task
                or type(warranty) not in (int,float)):
            return result
    except (IndexError,ValueError,TypeError,AttributeError):
        return result
    text=str(result.get('reply') or '')
    rows=[]
    for line in text.splitlines():
        if FRIDGE_TEXT.search(line) or re.fullmatch(
                r'(?:요청하신 조건에 맞는\s*)?(?:판매 가능\s*)?재고는 지금 없습니다[.]?',line.strip()):
            continue
        rows.append(line)
    rows=[
        f'삼성 일반형 냉장고 RT31CG5624S9 298L · B등급 · {payload["price"]:,}원 · 1대',
        f'결제서 금액 {payload["price"]:,}원 · 상품명에 ‘삼성무료설치’로 표시돼 있습니다. 별도 배송·설치비 항목은 없습니다.',
        f'보증 {warranty:g}시간',
        *rows,
    ]
    return {**result,'reply':'\n'.join(dict.fromkeys(rows))}


def fridge_direct(args):
    text='삼성 냉장고 RT31CG5624S9 G4e4eabdb B등급 결제서 주세요.'
    return {**args,'text':text,'data':{**(args.get('data') if isinstance(args.get('data'),dict) else {}),
                                        'sku':FRIDGE_SKU}}


def fridge_owner_price(root):
    prices=json.loads((root/'owner-prices.json').read_bytes())
    if isinstance(prices,dict):
        prices=[prices]
    return next((row.get('price') for row in reversed(prices)
                if row.get('sku')==FRIDGE_SKU and row.get('grade')=='B'),None)


def stock_reason(c,kit,root,now):
    if fridge_owner_price(root)!=FRIDGE_PRICE:
        return 'owner_price_mismatch'
    r=c.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
    r.raise_for_status()
    holds_path=root/'checkout-reservations.json'
    holds=json.loads(holds_path.read_bytes()) if holds_path.is_file() else {}
    units=[u for u in r.json()['units'] if u.get('sku')==FRIDGE_SKU and u.get('grade')=='B'
           and u.get('status','stock')=='stock' and u.get('unit') and (u.get('expires_at') or now+1)>now]
    if not units:
        return 'no_available_b_stock'
    certified=[u for u in units if u.get('kind')!='food' or u.get('cert')]
    if not certified:
        return 'food_certificate_missing'
    available=[u for u in certified if holds.get(u['unit'],{}).get('until',0)<=now]
    if not available:
        return 'reserved'
    return 'ready' if any(u.get('cert') for u in available) else 'ready_nonfood_without_cert'


def fridge_stock(c,kit,root,now):
    return stock_reason(c,kit,root,now).startswith('ready')


def fridge_lowest(c,kit,now,on_error=None):
    try:
        r=c.get('/api/forum',params={'limit':100})
        r.raise_for_status()
        return runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_front_copy')['lowest_fridge'](r.json(),kit.name,now)
    except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError) as error:
        if on_error:
            on_error(type(error).__name__)
        return False


def fridge_copy(lowest):
    value='지난번 냉장고 찾으셨죠? 삼성 일반형 RT31CG5624S9 298L 449,000원(B등급)'
    if lowest:
        value+=', 지금 게시판에 올라온 같은 냉장고 중 가장 싼 값입니다(1대).'
    else:
        value+='(1대)입니다.'
    return value+" '냉장고 결제서 주세요'라고 말씀하시면 결제서 드립니다."


REMINDER_TEXT='지난번 냉장고 찾으셨죠?'


def delivered_recent(root,name,mark,now,period):
    path=root/'customer-inquiries.jsonl'
    if not path.is_file():
        return None
    marker=mark.encode()
    last=None
    with path.open('rb') as stream:
        for line in stream:
            if marker not in line:
                continue
            try:row=json.loads(line)
            except (ValueError,UnicodeError):continue
            stamp=row.get('ts')
            if (type(stamp) in (int,float) and now-period<stamp<=now
                    and str(row.get('customer') or '').strip().casefold()==name and mark in str(row.get('reply') or '')):
                last=max(stamp,last or 0)
    return last


def fridge_recent(args,kit,result,root,now):
    name=str(args.get('claimed_from') or '').strip().casefold()
    identity=hashlib.sha256(name.encode()).hexdigest()
    def log(reason,error=None):
        item={'at':now,'buyer_hash':identity,'reason':reason}
        if error:
            item['error']=error
        payload=json.dumps(item)+'\n'
        try:
            with (root/'fridge-recommendations-54.log').open('a') as stream:
                stream.write(payload)
        except OSError:
            sys.stderr.write(payload)
    if not isinstance(result,dict) or not isinstance(result.get('reply'),str) or not result['reply'].strip():
        log('no_reply')
        return result
    if not args.get('task_id') or identity not in FRIDGE_TARGETS:
        log('missing_task' if not args.get('task_id') else 'not_target')
        return result
    path=root/'fridge-recommendations-54.json'
    position='cooldown'
    try:
        with (root/'fridge-recommendations-54.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            sent=json.loads(path.read_bytes()) if path.is_file() else {}
            previous=delivered_recent(root,name,REMINDER_TEXT,now,86400)
            if previous:
                if sent.get(identity)!=previous:
                    sent[identity]=previous
                    stage=path.with_suffix('.tmp')
                    stage.write_text(json.dumps(sent)+'\n')
                    stage.replace(path)
                log('daily_limit_after_delivery')
                return result
            position='inventory'
            with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as c:
                reason=stock_reason(c,kit,root,now)
                if not reason.startswith('ready'):
                    log(reason)
                    return result
                if reason=='ready_nonfood_without_cert':
                    log(reason)
                lowest=fridge_lowest(c,kit,now,lambda err:log('forum_unverified',err))
            position='presentation'
            notice=fridge_copy(lowest)
            if len(result['reply'])+len(notice)>470:
                log('reply_too_long_for_delivery_audit')
                return result
            log('eligible_lowest' if lowest else 'eligible_price_only')
            return {**result,'reply':result['reply'].rstrip()+'\n'+notice}
    except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError) as error:
        log(position+'_error',type(error).__name__)
        return result


def log_fridge_decline(args,root,now):
    text=str(args.get('text') or '')
    if not WARRANTY_DECLINE.search(text):
        return
    if not FRIDGE_TEXT.search(text):
        prior=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')['task_rows'](root,args.get('task_id'),now)
        if not any(FRIDGE_SKU in (r.get('quoted_skus') or ()) for r in prior):
            return
    text=re.sub(r'0x[0-9a-fA-F]{32,}|[A-Za-z0-9_-]{12,}(?:\.[A-Za-z0-9_-]{12,}){2}', '[가림]',text)[:600]
    digest=hashlib.sha256((str(args.get('task_id'))+'\n'+text).encode()).hexdigest()
    with (root/'fridge-warranty-declines-54.jsonl').open('a+') as sink:
        fcntl.flock(sink,fcntl.LOCK_EX)
        sink.seek(0)
        if not any(digest in line for line in sink):
            sink.write(json.dumps({'at':now,'digest':digest,'text':text},ensure_ascii=False)+'\n')


def handle(args,kit,run_base,guards):
    text=str(args.get('text') or '')
    root=Path('state')
    now=int(time.time())
    try:
        log_fridge_decline(args,root,now)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        pass
    if args.get('task_id') and fridge_requested(text,guards):
        try:
            price=fridge_owner_price(root)
        except (OSError,ValueError,TypeError,AttributeError):
            price=None
        if price!=FRIDGE_PRICE:
            return run_base(args,kit)
        if not checkout_requested(text):
            return fridge_preview(args,kit,root,now) or run_base(args,kit)
        result=fridge_checkout_copy(run_base(fridge_direct(args),kit),args['task_id'])
        data=result.get('data') if isinstance(result,dict) else None
        if isinstance(data,dict) and (data.get('checkout_jwt') or data.get('checkout_jwts')):
            with httpx.Client(base_url=kit.market,timeout=2,trust_env=False,follow_redirects=False) as c:
                if fridge_lowest(c,kit,now):
                    return {**result,'reply':result['reply'].rstrip()+'\n게시판 최저가입니다.'}
        return result
    result=run_base(args,kit)
    if FRIDGE_TEXT.search(text):
        return result
    return fridge_recent(args,kit,result,root,now)


def run(args,kit):
    return {'mode':'stock-checked refrigerator offer and visit reminder'}
