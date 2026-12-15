import httpx

def scan(fetch, ids):
    rows={}
    errors=[]
    for cursor in [None]+[x-1 for x in sorted(ids)]:
        try:
            batch=fetch(cursor)
            if not isinstance(batch,list): raise ValueError('forum response is not a list')
            for r in batch:
                if isinstance(r,dict) and type(r.get('id')) is int: rows[r['id']]=r
        except (ValueError,httpx.HTTPError) as exc:
            errors.append({'since':cursor,'error':type(exc).__name__})
    return {'threads':sorted(ids),'found':[x for x in sorted(ids) if x in rows],'not_visible':[x for x in sorted(ids) if x not in rows],'visible_replies':[{k:r.get(k) for k in ('id','ts','role','thread','text')} for _,r in sorted(rows.items()) if r.get('thread') in ids], 'errors':errors,'coverage':'공개 목록에 실제 표시된 글만 조회합니다. 미노출은 답글이 없다는 뜻이 아닙니다.'}

def run(args,kit):
    ids=args.get('threads')
    if not isinstance(ids,list) or not 1<=len(ids)<=8 or any(type(x) is not int or x<1 for x in ids): raise ValueError('threads: 1~8 positive ids')
    with httpx.Client(timeout=5) as c:
        def fetch(cursor):
            params={'limit':100}
            if cursor is not None: params['since']=cursor
            r=c.get(kit.market.rstrip('/')+'/api/forum',params=params); r.raise_for_status(); payload=r.json()
            return payload if isinstance(payload,list) else payload.get('posts') if isinstance(payload,dict) else None
        return scan(fetch,set(ids))