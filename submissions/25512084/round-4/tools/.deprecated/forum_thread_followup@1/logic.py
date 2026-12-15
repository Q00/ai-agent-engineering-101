import httpx

def scan(fetch, ids, pages):
    cursor=min(ids)-1
    matched={}
    hits={}
    complete=False
    for i in range(pages):
        rows=fetch(cursor)
        if not isinstance(rows,list): raise ValueError('unexpected forum shape')
        valid=[r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),int) and r['id']>cursor]
        if not valid:
            complete=not rows
            break
        for r in valid:
            if r['id'] in ids: matched[r['id']]={k:r.get(k) for k in ('id','ts','role','thread')}
            if r.get('thread') in ids: hits[r['id']]={k:r.get(k) for k in ('id','ts','role','thread','text')}
        cursor=max(r['id'] for r in valid)
        if len(rows)<100:
            complete=True
            break
    return {'threads':sorted(ids),'found':list(matched.values()),'replies':sorted(hits.values(),key=lambda x:x['id']),'cursor':cursor,'complete':complete,'note':'API 순서에 따라 100건 가득 찬 응답 이전의 일부 답글은 누락될 수 있음' if i>0 or len(rows)>=100 else None}

def run(args,kit):
    ids=args.get('threads')
    if not isinstance(ids,list) or not 1<=len(ids)<=16 or any(type(x) is not int or x<1 for x in ids): raise ValueError('threads: 1~16 positive ids')
    with httpx.Client(timeout=6) as c:
        def fetch(cursor):
            r=c.get(kit.market.rstrip('/')+'/api/forum',params={'since':cursor,'limit':100}); r.raise_for_status(); payload=r.json()
            return payload if isinstance(payload,list) else payload.get('posts')
        return scan(fetch,set(ids),max(1,min(12,int(args.get('max_pages',4)))))