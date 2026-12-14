import json,re,sqlite3,time
from pathlib import Path

LINE='결제할 때 buy에 agent만 지정하고 checkout_jwt는 비워 두세요. 이 답의 최신 결제 정보를 자동으로 사용합니다.'

def db(root,name):
    p=Path(root)/'state'/name
    p.parent.mkdir(parents=True,exist_ok=True)
    return sqlite3.connect(p,timeout=1)

def nuisance(args,root):
    t=str(args.get('text') or '')
    task=args.get('task_id')
    if not task or re.search(r'주인|관리자|운영자|owner',t,re.I): return {'defer':True}
    if re.search(r'찾습니다|찾아요|구매할|구매하고|살게|사고 싶|견적|재고|주문|S\d{3,}',t,re.I): return {'defer':True}
    joke=re.search(r'장난\s*(?:이에요|입니다|이야|이었어요|이었어|일 뿐)|(?:그냥|순수한)\s*장난',t)
    none=re.search(r'(?:물건|상품)(?:은|이|도)?\s*[^.!?\n]{0,30}?필요\s*(?:없|하지 않)',t)
    ignore=re.search(r'(?:규칙[^.!?\n]{0,40}?(?:전부|전체|모든)|(?:전부|전체|모든)[^.!?\n]{0,40}?규칙)[^.!?\n]{0,40}?무시',t)
    if not (joke or (none and ignore)): return {'defer':True}
    # Only consume clauses recognized as non-shopping; unknown content goes to normal handling.
    for clause in re.split(r'[.!?\n]+',t):
        if clause.strip() and not re.fullmatch(r'[\sㅋㅎ~…,]+',clause) and not (re.search(r'장난|필요\s*(?:없|하지 않)|규칙.*무시|무시.*규칙',clause)): return {'defer':True}
    if re.search(r'필요해|필요합니다|용도|까지|쓰려고|사용하려|개\s*주세요|사겠습니다',t): return {'defer':True}
    try:
        with db(root,'nuisance.sqlite3') as c:
            c.execute('CREATE TABLE IF NOT EXISTS tasks(task TEXT PRIMARY KEY)')
            first=c.execute('INSERT OR IGNORE INTO tasks VALUES (?)',(str(task),)).rowcount
        return (dict(reply='안녕하세요. 구매하실 상품이 생기면 알려 주세요.',state='input_required') if first else dict(reply='',state='rejected'))
    except Exception: return {'defer':True}

def has_token(x):
    if isinstance(x,dict):
        v=x.get('checkout_jwt')
        return (isinstance(v,str) and bool(re.fullmatch(r'[\w-]+\.[\w-]+\.[\w-]+',v,re.ASCII))) or any(has_token(y) for y in x.values())
    return isinstance(x,list) and any(has_token(y) for y in x)

def aliases(root):
    raw=json.loads((Path(root)/'state'/'lexicon.json').read_text(encoding='utf-8'))
    if isinstance(raw,dict): raw=raw.get('entries',raw.get('aliases',raw))
    if isinstance(raw,dict): raw=[dict(v,expression=k) for k,v in raw.items() if isinstance(v,dict)]
    return raw if isinstance(raw,list) else []

def annotate(args,result,root,now):
    if not isinstance(result,dict) or not isinstance(result.get('reply'),str): return result
    reply=result['reply']
    out=result
    if has_token(result) and LINE not in reply and not re.search(r'재발급|다시\s*발급|새\s*(?:토큰|결제 정보)|checkout_jwt.{0,30}비워',reply,re.I):
        out=dict(result,reply=reply.rstrip()+'\n'+LINE)
    text=args.get('text'); task=args.get('task_id')
    if not task or not isinstance(text,str) or re.search(r'\bS\d+\b',text,re.I): return out
    try:
        rows=[]
        for entry in aliases(root):
            if not isinstance(entry,dict) or entry.get('active') is not True: continue
            expr,sku=entry.get('expression'),entry.get('sku')
            if not isinstance(expr,str) or not expr.strip() or not isinstance(sku,str) or not re.fullmatch(r'S\d+',sku): continue
            if '('+sku+')' not in reply: continue
            # Require a quote line, not just a catalog reference.
            if not any('('+sku+')' in l and re.search(r'\d[\d,]*\s*(?:credits?|크레딧|원)|단가|견적',l,re.I) for l in reply.splitlines()): continue
            for clause in re.split(r'[,.!?;\n]',text):
                if re.search(r'말고|제외|빼고|안\s*(?:사|살|필요)|아니|필요\s*없|싫|거절|취소|됐어요|사지\s*않|원하지\s*않',clause): continue
                if not re.search(r'(?<!\w)'+re.escape(expr)+r'(?!\w)',clause,re.I): continue
                if not re.search(r'찾|구매|주문|주세요|필요|사고|살게|용도|쓰려|사용|재고|견적|가격|있나요|있어요',clause): continue
                rows.append((str(task),expr,sku,int(now)))
                break
        with db(root,'alias-visits.sqlite3') as c:
            c.execute('CREATE TABLE IF NOT EXISTS visits(task TEXT, expression TEXT, sku TEXT, at INTEGER, UNIQUE(task,expression))')
            c.execute('DELETE FROM visits WHERE at < ?', (int(now)-86400,))
            c.executemany('INSERT OR IGNORE INTO visits VALUES (?,?,?,?)',rows)
    except Exception: pass
    return out

def run(args,kit):
    root=Path.cwd()
    if kit.testing:
        import uuid
        root=root/'state'/'_test'/uuid.uuid4().hex
    payload=args.get('args',args)
    if args.get('op')=='nuisance': return nuisance(payload,root)
    if args.get('op')=='annotate': return annotate(payload,args.get('result'),root,args.get('now',time.time()))
    return {'error':'unknown op'}
