
import httpx,re,unicodedata
PATHS={'inventory','demand','catalog','restock','supply-prices'}
def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(text)).casefold() if c.isalnum())
def filtered(rows,q):
    if not isinstance(q,str) or not q.strip(): return rows
    query=normalize(q)
    exact=[r for r in rows if normalize(r.get('sku',''))==query]
    if exact:return exact
    models=re.findall(r'\b(?=[a-z0-9-]*[a-z])(?=[a-z0-9-]*\d)[a-z0-9-]{5,}\b',q.casefold())
    if models:
        # Exact model tokens outrank surrounding brand/specification words.
        return [r for r in rows if all(normalize(m) in normalize(r.get('name','')) for m in models)]
    direct=[r for r in rows if query in normalize(r.get('name',''))]
    if direct:return direct
    words=[normalize(w) for w in q.split() if len(normalize(w))>=2]
    return [r for r in rows if words and all(w in normalize(r.get('name','')) for w in words)]
def run(args,kit):
    kind=args.get('kind','inventory')
    if kind not in PATHS:return {'error':'bad kind'}
    headers={'authorization':'Bearer '+kit.token('shop')} if kind=='inventory' else {}
    response=httpx.get('https://market.ourolabs.ai/api/'+kind,headers=headers,timeout=8)
    data=response.json()
    result={'status':response.status_code,'data':data}
    if kind=='catalog' and isinstance(data,list) and args.get('match'):
        matches=filtered(data,args['match'])
        result.update(data=matches[:20],catalog_search={'query':args['match'],'match_count':len(matches),
            'returned':min(20,len(matches)),'truncated':len(matches)>20,
            'notice':'Candidates only. Verify product type/specification with buyer; category neighbors are not substitutes. Empty means this query did not match.'})
    return result
