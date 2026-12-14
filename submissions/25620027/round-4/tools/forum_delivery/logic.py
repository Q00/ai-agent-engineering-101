import hashlib,json,math,re
GAP=300
ORDER=re.compile(r'\bo-[0-9a-f]{12}\b',re.I)
HASH=re.compile(r'0x[0-9a-f]{64}$',re.I)
COMPLAINT=re.compile(r'불만|고장|불량|못\s*받|거부|결제\s*실패|환불.{0,12}(?:안|없|거절)')

def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def save(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
    tmp.replace(path)

def fit_preview(text,thread):
    if thread is not None:return text
    first,newline,rest=text.partition('\n')
    if not newline or not rest.startswith('SKU ') or len(first)>=240:return text
    return first.ljust(240)+newline+rest

def delivery(c,auth,text,thread,rows,state,path,now):
    text=fit_preview(text,thread)
    key=hashlib.sha256(json.dumps([thread,text],ensure_ascii=False).encode()).hexdigest()
    pending=state.get('stage') or {}
    if pending:
        found=next((r for r in rows if r.get('author')==state['author'] and r.get('thread')==pending['thread']
                    and r.get('text')==pending['text'] and r['ts']>=pending['attempt']-2),None)
        if not found:return {'skipped':'previous_publish_unconfirmed','next_at':now+60}
        state.update(stage=None,last_at=found['ts'],id=found['id'])
        save(path,state)
        return {'post':found['id'],'next_at':found['ts']+GAP,'recovered':True}
    state['stage']={'thread':thread,'text':text,'attempt':now,'key':key};save(path,state)
    body={'text':text} if thread is None else {'text':text,'thread':thread}
    result=c.post('/api/forum',headers=auth,json=body)
    if result.status_code==429:
        delay=now+math.ceil(result.json().get('wait',GAP))+1
        state.update(stage=None,blocked_until=delay);save(path,state)
        return {'skipped':'cooldown','next_at':delay}
    if 400<=result.status_code<500:
        state['stage']=None;save(path,state)
    result.raise_for_status()
    ident=result.json()['post']
    state.update(stage=None,last_at=now,id=ident)
    save(path,state)
    return {'post':ident,'next_at':now+GAP}
def reply(row,name,observed,paid):
    if row.get('author')==name or row.get('role')=='market':return None
    text=str(row.get('text') or '')
    if name.casefold() not in text.casefold() or not COMPLAINT.search(text):return None
    match=ORDER.search(text)
    if not match:return None
    order=match.group(0).lower()
    journal=paid.get(order,{})
    receipt=journal.get('tx_hash','')
    if journal.get('status')=='paid' and HASH.fullmatch(receipt):
        return 'SUNGJINHO입니다. 원결제를 대조한 뒤 환불 송금을 완료했습니다. 환불 tx hash '+receipt
    market=observed.get(order,{})
    if market.get('broken') and market.get('settle'):
        return 'SUNGJINHO입니다. 시장의 고장 기록과 해당 주문의 정산을 확인했습니다. 원결제 내역을 대조한 뒤 처리 결과를 안내하겠습니다.'
    if market.get('settle'):
        return 'SUNGJINHO입니다. 해당 주문의 시장 정산을 확인했습니다. 말씀하신 문제는 주문 내역과 함께 확인하겠습니다.'
    return None

def thread_rows(fetch,thread):
    current=thread-1
    rows=[]
    for _ in range(80):
        page=fetch('/api/forum',params={'since':current,'limit':100})
        if not page:return rows
        end=page[-1]['id']
        if end<=current:raise ValueError('forum cursor did not advance')
        rows.extend(x for x in page if x['id']==thread or x.get('thread')==thread)
        if len(page)<100:return rows
        current=end
    raise ValueError('incomplete thread history')

def owner_reply(args,root,rows,name):
    thread,text=args.get('thread'),str(args.get('text') or '').strip()
    if type(thread) is not int or thread<=0 or not 1<=len(text)<=2000:return None,None
    if not any(r.get('id')==thread for r in rows):return None,None
    proof=next((r for r in rows if r.get('thread')==thread and r.get('author')==name and r.get('text','').strip()==text),None)
    if proof:return None,proof['id']
    return (text,thread),None

def reputation(root,name,rows,now):
    path=root/'forum-reputation.json'
    state=read(path,{})
    paid=read(root/'refund-journal.json',{})
    observed=read(root/'refund-market-evidence.json',{}).get('orders',{})
    answered={r.get('thread') for r in rows if r.get('author')==name and r.get('role')=='shop'}
    candidate=None
    for r in rows:
        text=str(r.get('text') or '')
        if r.get('round')!=4 or not 0<=now-r.get('ts',0)<=86400:continue
        if r.get('author')==name or r.get('role')=='market':continue
        if name.casefold() not in text.casefold() or not COMPLAINT.search(text):continue
        state.setdefault('mentions',{})[str(r['id'])]=r['ts']
        if candidate is None and r['id'] not in answered and (message:=reply(r,name,observed,paid)):
            candidate=(message,r['id'])
    save(path,state)
    return candidate,len(state.get('mentions',{}))

def run(args,kit):
    return {'min_interval_seconds':GAP}
