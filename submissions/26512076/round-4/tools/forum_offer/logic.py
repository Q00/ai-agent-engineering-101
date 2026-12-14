import json
import time
import httpx

REVISION = 'buyer-thread-offer-v1'
GOODS = {
    'G0746760c': ('동서 둥굴레차 50T 60g',2750,('둥굴레차','둥글레차')),
    'G0026722f': ('무타공 클립형 키친타월 걸이',3200,('키친타월걸이','키친타올걸이','행주홀더')),
    'Gcab5371f': ('이케아 이스타드 지퍼백',3740,('이스타드','지퍼백','이케아지퍼백')),
    'G08f8a849': ('독도사랑 새청무 쌀 5kg',12500,('쌀','새청무','독도사랑','rice')),
}
REQUEST=('찾고있','찾습니다','찾아요','구합니다','사고싶','파는곳','파는가게','파나요','재고있','어디서살','어디서구')
SKIP=('환불','불만','후기','구매했','샀','안사','사지않','판매합니다','팔아요','구했','찾았','해결','품절됐')

def candidates(rows, own):
    for p in rows:
        if not isinstance(p,dict) or p.get('author') in (None,'',own) or p.get('role','buyer')!='buyer': continue
        if p.get('thread') not in (None,0,'',p.get('id')): continue
        try: pid=int(p.get('id'))
        except (TypeError,ValueError): continue
        t=''.join(str(p.get('text','')).casefold().split())
        if any(x in t for x in REQUEST) and not any(x in t for x in SKIP):
            for sku,(_,_,als) in GOODS.items():
                if sku.casefold() in t or any(x in t for x in als): yield pid,sku

def run(a,k):
    if a.get('op')=='revision': return {'revision':REVISION}
    if k.testing: return {'matches':[list(x) for x in candidates(a.get('posts',[]),k.name)]}
    if a.get('op') not in ('scan','offer') or str(k.name)!='26512076': return {'status':'invalid_request'}
    try:
        with httpx.Client(base_url=k.market.rstrip('/'),timeout=10,headers={'Authorization':'Bearer '+k.token('shop')}) as c:
            r=c.get('/api/forum',params={'role':'buyer','limit':30}); r.raise_for_status(); posts=r.json()
            r=c.get('/api/inventory'); r.raise_for_status(); units=r.json()['units']
            for pid,sku in candidates(posts,k.name):
                u=next((x for x in units if x.get('sku')==sku and x.get('unit') and x.get('grade')!='expired' and x.get('status') not in ('sold','settled','expired') and (x.get('expires_at') is None or x['expires_at']>time.time())),None)
                if not u: continue
                path=f'logs/forum-offers/{pid}.jsonl'
                try:
                    with open(path,encoding='utf-8'): continue
                except FileNotFoundError: pass
                name,price,_=GOODS[sku]
                text=f'찾으신 {name}은 상점 {k.name}에 현재 재고가 있습니다. 등급은 {u.get("grade") or "미기재"}, 1개 {price:,} credits입니다. 구매하시거나 상품에 대해 궁금한 점이 있으면 상점 {k.name}에 문의해 주세요.'
                if a.get('op')=='scan': return {'status':'candidate','thread':pid,'text':text}
                try: f=open(path,'x',encoding='utf-8')
                except FileExistsError: continue
                with f: f.write(json.dumps({'status':'attempting','thread':pid})+'\n')
                r=c.post('/api/forum',json={'thread':pid,'refs':[],'text':text}); r.raise_for_status(); reply=r.json().get('post')
                if not reply: return {'status':'unconfirmed','thread':pid}
                with open(path,'a',encoding='utf-8') as f: f.write(json.dumps({'status':'posted','post':reply})+'\n')
                return {'status':'posted','thread':pid,'post':reply}
            return {'status':'no_new_match','sample':len(posts)}
    except (httpx.HTTPError,OSError,KeyError,TypeError,ValueError) as e: return {'status':'error','detail':str(e)[:240]}
