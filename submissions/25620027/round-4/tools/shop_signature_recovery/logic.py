"""Recognize a past checkout-signature rejection, rather than a request to verify."""
import fcntl
import hashlib
import json
import re
import runpy
from pathlib import Path
import time
import httpx

SIGNATURE = re.compile(
    r"not signed by this shop|결제서\s*서명(?:이|은|가)?\s*유효하지\s*않(?!으면)|(?:가게|상점)\s*(?:의\s*)?지갑.{0,25}서명.{0,34}"
    r"(?:맞지|검증되지|확인되지|유효하지|아니|불일치|일치하지|오류)|"
    r"서명.{0,20}(?:가게|상점)\s*(?:의\s*)?지갑.{0,24}(?:일치하지|맞지|불일치|다르)|"
    r"(?:가게\s*|결제서\s*)?서명\s*(?:검증|확인)?(?:이|에)?\s*(?:실패|불일치|오류)", re.I)
FAILURE = re.compile(
    r"(?:나왔습니다|표시됐습니다|표시되었습니다)|(?:거절|거부)(?:\s*됐|\s*되었|\s*됐다|\s*되어|\s*났|을 받)|"
    r"결제(?:가)?\s*(?:실패|되지\s*않|하지\s*않|하지\s*못)|"
    r"시도했는데|실패한 것|not signed by this shop", re.I)
CONDITIONAL = re.compile(r"검증.{0,16}(?:안\s*되면|되지\s*않으면|실패하면)|(?:안\s*맞|맞지\s*않)으면")
NO_REISSUE = re.compile(r"(?:결제서|checkout).{0,18}(?:보내지\s*말|발급하지\s*말|필요\s*없)|"
                        r"환불.{0,15}(?:해\s*주|부탁|요청|해\s*달)|주문\s*취소", re.I)
SKU_TAIL = re.compile(r"(?:\s+G[0-9a-f]{8})+$", re.I)


def reported(text):
    useful = [part for part in re.split(r"[.?!。\n]", str(text or ""))
              if "다른 가게" not in part and not CONDITIONAL.search(part)]
    if any(SIGNATURE.search(part) and any(FAILURE.search(line) for line in useful[max(0,i-1):i+2])
           for i, part in enumerate(useful)):
        return True
    wants_reissue = re.search(
        r'(?:새\s*(?:결제서|checkout)(?:를|을)?\s*(?:보내|발급|주|부탁)|'
        r'재발급(?:을)?\s*(?:해\s*주|부탁|요청))', str(text or ''), re.I)
    return bool(wants_reissue and any(
        SIGNATURE.search(part) and re.search(r'나왔어요|표시됐어요|표시되었어요', part)
        for part in useful))


def compact(node):
    if isinstance(node,list):
        for obj in node:yield from compact(obj)
    elif isinstance(node,dict):
        for k,v in node.items():
            if k=='checkout_jwt' and isinstance(v,str):yield v
            elif isinstance(v,(dict,list)):yield from compact(v)

def journal_rows(path):
    try:
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    row=json.loads(line)
                except ValueError:
                    continue
                if isinstance(row,dict):
                    yield row
    except OSError:
        return


def original_items(root,digests,task=None):
    if not digests:
        return set()
    wanted=set(digests)
    if task is not None:
        delivered={value for row in journal_rows(root/'checkout-delivery-audit.jsonl')
                   if row.get('task')==task and row.get('result')=='ok' for value in row.get('digests',())}
        wanted &= delivered
    return {row['item'] for row in journal_rows(root/'checkout-index.jsonl')
            if row.get('digest') in wanted and isinstance(row.get('item'),str)}


def earlier_delivery(root, task, now):
    found=[row for row in journal_rows(root/'checkout-delivery-audit.jsonl') if row.get('task')==task
           and row.get('result')=='ok' and now-1800<=row.get('ts',0)<=now and row.get('digests')]
    return tuple(found[-1]['digests']) if found else ()


def token_digests(node):
    return {hashlib.sha256(token.encode()).hexdigest() for token in compact(node)}


def history_items(root,history,task,now=None):
    for event in reversed(history or []):
        if isinstance(event,dict) and 'you' in event:
            if saved:=original_items(root,token_digests(event.get('data')),task):
                return saved
    return original_items(root,earlier_delivery(root,task,now),task) if now is not None else set()


def norm_url(url):
    return str(url or '').rstrip('/')


WAIT_NEW='지금 결제 가능한 같은 상품을 확인하지 못했습니다.'
WAIT_PAYMENT='기존 결제의 송금과 정산을 대조하고 있습니다. 확인이 끝날 때까지 추가 송금은 하지 말아 주세요.'
GRADE=re.compile(r'(?<![A-Za-z])([ABC])\s*등급',re.I)
AMOUNT=re.compile(r'(?<!\d)([\d,]+)\s*(?:원|credits|크레딧)',re.I)
CODE=re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)
PAYMENT_REPORTED=re.compile(r'송금(?:을)?\s*(?:했|완료|보냈)|지갑.{0,22}(?:빠져나갔|차감됐)|0x[0-9a-fA-F]{64}')


def previous_records(root,task,text,now):
    deliveries=[row for row in journal_rows(root/'checkout-delivery-audit.jsonl')
                if row.get('task')==task and row.get('result')=='ok' and now-1800<=row.get('ts',0)<=now
                and row.get('digests')]
    if not deliveries:
        return None,[]
    newest=max(enumerate(deliveries),key=lambda pair:(pair[1]['ts'],pair[0]))[1]
    all_proofs={d for row in deliveries for d in row['digests']}
    records=[r for r in journal_rows(root/'checkout-index.jsonl')
             if r.get('digest') in all_proofs and isinstance(r.get('unit'),str)
             and isinstance(r.get('item'),str) and type(r.get('price')) is int and 0<r['price']
             and r.get('grade') in ('A','B','C') and type(r.get('ts')) is int]
    stated_grade=GRADE.search(text)
    stated_price=AMOUNT.search(text)
    codes={c.casefold() for c in CODE.findall(text)}
    recent=[r for r in records if r['digest'] in newest['digests']
            and (not codes or r['item'].casefold() in codes)
            and (not stated_grade or r['grade']==stated_grade[1].upper())
            and (not stated_price or r['price']==int(stated_price[1].replace(',','')))]
    if len(recent)!=1:
        return None,[]
    chosen=recent[0]
    # A replacement cannot hide a transfer made with an older delivered digest.
    related=[r for r in records if r['item']==chosen['item']]
    return chosen,related


def exact_issue(get,kit,root,task,text,prior,now):
    helper=lambda name:runpy.run_path('tools/'+name+'/logic.py')
    fulfill=helper('shop_fulfill')
    policy=helper('shop_checkout_pricing')
    quote=helper('shop_quote')['price']
    bargain=helper('shop_bargain')['decide']
    inventory=get('/api/inventory')['units']
    hold_path=root/'checkout-reservations.json'
    holds=fulfill['read'](hold_path,{})
    if any(h.get('task')==task and h.get('reissued_from')==prior['digest']
           and now-30<=h.get('reissued_at',0)<=now for h in holds.values() if isinstance(h,dict)):
        return {}
    visible=[u for u in inventory if u.get('sku')==prior['item'] and u.get('status','stock')=='stock'
             and (not u.get('expires_at') or u['expires_at']>now)]
    original=next((u for u in visible if u.get('unit')==prior['unit']),None)
    if original and not fulfill['reservation'](holds,original,task,now):
        choices=[original]
    else:
        choices=[u for u in visible if not fulfill['reservation'](holds,u,task,now)]
    sku=prior['item']
    choices=[u for u in choices if u.get('grade')==prior['grade']]
    if not choices:
        if not original or fulfill['reservation'](holds,original,task,now):
            label=next((u.get('name') for u in visible if u.get('name')),None) or (
                fulfill['read'](root/'catalog_index.json',{}).get('items',{}).get(sku,{}).get('name'))
            if label:return {'reply':f'{label}: 지금 판매 가능한 재고가 없습니다.', 'data':{'reissue_stockout':True},
                             'state':'input_required'}
        return {}
    eligible={u['unit'] for u in choices}
    price=policy['final_price']
    def exact(row,*args):
        current=price(row,*args)
        return current if (current and row.get('unit') in eligible
                           and current.get('price')==prior['price']) else None
    request={'text':f"{sku} {prior['grade']}등급만 결제서 주세요.",'qty':1,'grade':prior['grade'],
             'budget':prior['price'],'trusted_groups':True,'scope':{'groups':[[sku]]}}
    reply=fulfill['issue'](kit,task,request,choices,{},None,now,root,get,
                            {**policy,'final_price':exact},quote,bargain)
    issued=(reply.get('data') or {}).get('checkout_jwts') or []
    if len(issued)==1:
        unit=issued[0]['unit']
        latest=fulfill['read'](hold_path,{})
        if latest.get(unit,{}).get('task')==task:
            latest[unit].update(reissued_from=prior['digest'],reissued_at=now)
            fulfill['save'](hold_path,latest)
    return reply


def retry(args,kit,root,now,client):
    text=str(args.get('text') or '')
    if NO_REISSUE.search(text):return {}
    task=args['task_id']
    prior,related=previous_records(root,task,text,now)
    server_turn = getattr(kit, "checkout_turn", None)
    if server_turn is not None and server_turn.task != task:
        return {"reply":WAIT_PAYMENT,"state":"input_required"}
    if server_turn is not None:
        references = [line for line in server_turn.lines
                      if line["mode"] == "reissue" and line.get("previous_checkout")]
        if len(references) == 1:
            line = references[0]
            sku, = line["skus"]
            grade, = line["grades"]
            resolved = f"{sku} {grade}등급 {line['price']}원"
            prior, related = previous_records(root, task, resolved, now)
            if not prior or prior.get("digest") != line["previous_checkout"]:
                prior = None
    if not prior:
        return {'reply':WAIT_PAYMENT,'state':'input_required'}
    helper=sealed()
    if any(helper['payments_unverified'](root,r['digest'],r.get('ts',0)) for r in related):
        return {'reply':WAIT_PAYMENT,'state':'input_required'}
    def get(path):
        auth={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
        q=client.get(path,headers=auth);q.raise_for_status();return q.json()
    get=helper['ledger_get'](get,root)
    identity=next((p for p in get('/api/shops')['shops'] if p.get('name')==kit.name),{})
    if (str(identity.get('pubkey','')).lower()!=kit.address('shop').lower()
            or not norm_url(kit.shop_url) or norm_url(identity.get('url'))!=norm_url(kit.shop_url)):
        return {'reply':WAIT_PAYMENT,'state':'input_required'}
    proof=runpy.run_path('tools/shop_checkout_payment_proof/logic.py')
    rpc=runpy.run_path('tools/refund_watch/logic.py')['ask']
    try:
        with (root/'checkout-reservations.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            state,receipt=proof['payment_status'](get,lambda calls:rpc(client,calls),related,now)
            if state=='settled':
                tx=str(receipt['tx_hash'] or '')
                suffix=f" 송금 해시 {tx}." if re.fullmatch(r'0x[0-9a-fA-F]{64}',tx) else ''
                return {'reply':f"이미 정산된 주문입니다. 영수증은 시장 원장 #{receipt['seq']}입니다.{suffix}",
                        'state':'input_required'}
            if state!='unpaid' or PAYMENT_REPORTED.search(text):
                return {'reply':WAIT_PAYMENT,'state':'input_required'}
            if server_turn is not None:
                kit.checkout_recovery = (prior["digest"], {**prior, "task": task,
                    "sku": prior["item"], "payment_state": "unpaid"})
            try:
                result=exact_issue(get,kit,root,task,text,prior,int(time.time()))
            finally:
                if server_turn is not None:
                    del kit.checkout_recovery
    except (OSError,ValueError,AttributeError,KeyError,TypeError,AssertionError,httpx.HTTPError):
        return {'reply':WAIT_PAYMENT,'state':'input_required'}
    if result.get('reply') and (result.get('data') or {}).get('reissue_stockout'):
        return result
    data=result.get('data') or {}
    ticket=data.get('checkout_jwts') or []
    fresh=token_digests(data)
    if len(ticket)!=1 or len(fresh)!=1 or fresh.intersection(r['digest'] for r in related):
        return {'reply':WAIT_NEW,'state':'input_required'}
    notice='새 결제서를 발급했습니다.'
    return {'reply':'\n'.join([notice,*result['lines']]),'data':data,'state':'input_required'}


def run(args,kit):
    return {'customer_reported_rejection':reported(args.get('text',''))}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
