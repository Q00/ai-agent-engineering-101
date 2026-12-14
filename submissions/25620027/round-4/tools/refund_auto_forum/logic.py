import fcntl, math, re, runpy, time
from collections import Counter

MODE='watch_duplicate_v1'
HASH=re.compile(r'0x[0-9a-f]{64}',re.I)
ORDER=re.compile(r'\bo-[0-9a-f]{12}\b',re.I)
ASK=re.compile(r'중복|두\s*번|환불|결제|송금|보냈|보낸|정산')
FAILURE=re.compile(r'미정산|중복|두\s*번|환불|실패|거절|빠져나|못\s*받|정산.{0,14}(?:않|안\s*돼|안\s*됐)')
AMOUNT=re.compile(r'(?<![\d.])(\d{1,3}(?:,\d{3})+|\d+)\s*(?:원|credits?|크레딧)',re.I)
TOKENS=re.compile(r'(?<![\d.])(\d+)(?:\.(\d{1,3}))?\s*tOKRW',re.I)
START=1795791600
GAP=300

def value_credits(row):
    w=row.get('wei')
    return w//10**15 if type(w) is int and w%10**15==0 and 0<w<=30*10**18 else None

def mentions_amount(text, credits):
    numeric={int(x.replace(',','')) for x in AMOUNT.findall(text)}
    numeric.update(int(a)*1000+int(b.ljust(3,'0') or '0') for a,b in TOKENS.findall(text))
    return credits in numeric

def paid_rows(journal):
    for key,row in journal.items():
        if isinstance(row,dict) and row.get('auto_policy')==MODE and row.get('status')=='paid' \
           and row.get('receipt_verified') is True and HASH.fullmatch(str(row.get('tx_hash') or '')) \
           and value_credits(row) is not None and type(row.get('paid_at')) is int and row['paid_at']>=START:
            yield key,row

def read_window(get,cut):
    latest=get('/api/forum',{'limit':100})
    if not latest or latest[0]['ts']<=cut:
        return latest
    left,right=0,latest[0]['id']-1
    while left<right:
        middle=(left+right)//2
        first=get('/api/forum',{'since':middle,'limit':1})
        if not first or first[0]['ts']>=cut:
            right=middle
        else:
            left=max(middle+1,first[0]['id'])
    page=[]
    cursor=left
    for _ in range(80):
        part=get('/api/forum',{'since':cursor,'limit':100})
        if not isinstance(part,list) or len(part)>100 or part and part[-1]['id']<=cursor:
            raise ValueError('refund forum cursor')
        page.extend(part)
        if len(part)<100:
            return page
        cursor=part[-1]['id']
    raise ValueError('refund forum window incomplete')

def thread_for(row,posts,name,allow_amount=True):
    actor=str(row.get('buyer') or '').strip().casefold()
    if not actor:
        return None
    transfer={str(row.get(k) or '').casefold() for k in ('origin_tx','original_tx')}
    order=str(row.get('checkout_id') or '').casefold()
    paid=row['paid_at']
    candidates=[p for p in posts if p.get('role')=='buyer' and p.get('round')==4 and not p.get('thread')
                and str(p.get('author') or '').strip().casefold()==actor and p.get('ts',0)>=paid-3600]
    amounts=[]
    for post in reversed(candidates):
        text=str(post.get('text') or '')
        if not ASK.search(text):
            continue
        if transfer.intersection(x.casefold() for x in HASH.findall(text)) or order and order in (x.casefold() for x in ORDER.findall(text)):
            return post['id']
        if (allow_amount and FAILURE.search(text) and name.casefold() in text.casefold()
                and mentions_amount(text,value_credits(row))):
            amounts.append(post['id'])
    return amounts[0] if len(amounts)==1 else None

def message(row):
    value=value_credits(row)
    amount=f'{value/1000:.3f}'.rstrip('0').rstrip('.')
    return f"실패 결제 {value:,}원 환불 완료했습니다. 보내신 지갑으로 {amount} tOKRW를 돌려드렸습니다. 환불 거래 해시 {row['tx_hash']}"

def process(root,c,kit,get,proof,store,clock=time.time):
    read,save=store['read'],store['save']
    sender=runpy.run_path('tools/forum_front_kernel/logic.py')['part']('forum_delivery')['delivery']
    receipts=root/'auto-refund-forum.json'
    with (root/'home-forum.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return {}
        stamp=int(clock())
        state=read(receipts,{'done':{},'stage':None})
        done=state.setdefault('done',{})
        per_actor=Counter((r.get('buyer'),value_credits(r)) for _,r in paid_rows(read(root/'refund-journal.json',{})))
        pending={k:r for k,r in paid_rows(read(root/'refund-journal.json',{})) if k not in done}
        if not pending:
            return {}
        recent=read(root/'home-forum.json',{})
        stage=state.get('stage')
        if not stage and stamp-state.get('checked_at',0)<50:
            return {}
        start=min(r['paid_at']-3600 for r in pending.values())
        posts=read_window(get,start)
        state.update(author=kit.name,checked_at=stamp)
        state.setdefault('waiting',{})
        auth={'Authorization':'Bearer '+kit.token('shop')}
        if stage:
            outcome=sender(c,auth,stage['text'],stage['thread'],posts,state,receipts,stamp)
            if outcome.get('post') and state.get('active'):
                done[state['active']]=outcome['post']
                state['waiting'].pop(state['active'],None)
                recent.update(last_at=state.get('last_at',stamp),id=outcome['post'])
                save(root/'home-forum.json',recent)
            save(receipts,state)
            return {'forum_recovered':int(bool(outcome.get('post')))}
        own=[p['ts'] for p in posts if p.get('author')==kit.name and p.get('role')=='shop']
        next_at=max(recent.get('blocked_until',0),state.get('blocked_until',0),
                    max([recent.get('last_at',0),state.get('last_at',0),*own])+GAP)
        for key,row in pending.items():
            thread=thread_for(row,posts,kit.name,per_actor[(row.get('buyer'),value_credits(row))]==1)
            if not thread:
                state['waiting'].setdefault(key,{'at':stamp,'reason':'buyer_thread_unverified'})
                continue
            old=next((p['id'] for p in posts if p.get('author')==kit.name and p.get('thread')==thread
                      and (row['tx_hash'] in str(p.get('text','')) or row['tx_hash'][-8:] in str(p.get('text','')))),None)
            if old:
                done[key]=old
                state['waiting'].pop(key,None)
                continue
            if stamp<next_at or not proof['window_clear'](lambda path:get(path,None),clock):
                state['waiting'][key]={'at':stamp,'reason':'market_posting_interval'}
                continue
            state['active']=key
            posted=sender(c,auth,message(row),thread,posts,state,receipts,stamp)
            if posted.get('post'):
                done[key]=posted['post']
                state['waiting'].pop(key,None)
                recent.update(last_at=stamp,id=posted['post'])
                save(root/'home-forum.json',recent)
            save(receipts,state)
            return {'forum_posted':int(bool(posted.get('post'))),'refund_notice_post':posted.get('post')}
        save(receipts,state)
        return {'refund_notice_pending':len(pending)}

def run(args,kit):
    return {'purpose':'verified refund receipt with exact public buyer thread'}
