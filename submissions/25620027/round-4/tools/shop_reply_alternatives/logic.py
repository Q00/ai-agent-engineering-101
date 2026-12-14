import fcntl
import hashlib
import json
import re
import runpy
from collections import Counter
from pathlib import Path

import httpx

ASK = re.compile(r'있(?:나|습|어|는지|을까요)|없(?:나|을까요)|재고|찾|필요|가격|사고|구매|주문|결제서|주세요|부탁|파나요')
REFUND = re.compile(r'환불|중복\s*송금|정산\s*거절|주문\s*취소|결제\s*취소|서명.{0,24}(?:오류|거절|맞지|일치하지|불일치|실패)'
                    r'|(?:결제서|checkout).{0,20}(?:보내지\s*(?:말|마)|발급하지\s*(?:말|마)|필요\s*없)',re.I)
DECLINE = re.compile(r'안\s*(?:사[요겠는니]|산다|살게|살래|삽니다)|사지\s*않|구매\s*(?:안|하지\s*않)|필요\s*없|제외해|말고')
CONDITION = re.compile(r'(?:않으면|안\s*되면|비싸면|없으면|할\s*경우)')
PRONOUN = re.compile(r'^(?:그건|그\s*거|그\s*품목|그\s*상품|그\s*대안|그\s*추천|추천하신)')
EXAMPLE = (
    ('맥주', r'맥주', r'맥주(?!\s*효모)'),
    ('우유', r'(?<!두)우유', r'우유|멸균유'),
    ('김', r'(?<![가-힣])(?:구운\s*|조미\s*|도시락\s*)?김(?=(?:은|이|도|을|만|과|하고|랑)?(?:\s|$|[?.,·]))',
     r'조미김|구운\s*김|도시락\s*김|김밥\s*김|돌김|돌자반|김자반|김\s+\d'),
)
PURPOSE = (
    (r'안주',r'해산물|생선|나물|반찬|과자|안주'),
    (r'아침|아침밥',r'계란|우유|두유|요거트|빵|곡물|쌀'),
    (r'찌개|국거리',r'두부|나물|김치|채소|국거리'),
    (r'간식',r'과일|과자|빵|요거트|간식'),
)
CODE = re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)
TASK_FIELD = 'checkout-alternative-scope.json'


def module(name):
    return runpy.run_path('tools/'+name+'/logic.py')


def read(path, default):
    try: return json.loads(path.read_bytes())
    except (OSError,ValueError): return default


def catalog(root):
    items=read(root/'catalog_index.json',{}).get('items') or {}
    return {k:{**r,'sku':k} for k,r in items.items() if isinstance(r,dict)}


def key(value):
    return str(value or '').rstrip('/').casefold()


def recent_popular(root,kit,now):
    return module('shop_alternative_rank')['recent_popular'](root,kit,now)


def recommend(args,kit,root,now,blocked,items,matcher,choose,existing=None):
    text=str(args.get('r4_original_inquiry') or args.get('text') or '').strip()[:1500]
    task=args.get('task_id')
    if (not isinstance(task,str) or REFUND.search(text) or not (ASK.search(text) or
            any(re.fullmatch(pattern,text) for _,pattern,_ in EXAMPLE))):return {}
    now=int(now)
    prior_data=(existing or {}).get('data') or {}
    prior=prior_data.get('checkout_jwts') or []
    if prior_data.get('checkout_jwt') and not prior:return {}
    excluded=blocked|{q['sku'] for q in prior if q.get('sku')}
    payment=module('shop_waiting_options')
    rank=module('shop_alternative_rank')
    policy,fulfill,pricing,bargain=(module(name) for name in
            ('shop_checkout_pricing','shop_fulfill','shop_quote','shop_bargain'))
    card=payment['card_for'](root,args.get('claimed_from'))
    fallback=[] if card else recent_popular(root,kit,now)
    with (root/'checkout-reservations.lock').open('a') as lock, httpx.Client(
            base_url=kit.market,timeout=3,trust_env=False,follow_redirects=False) as client:
        fcntl.flock(lock,fcntl.LOCK_EX)
        def get(path):
            headers={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            reply=client.get(path,headers=headers)
            reply.raise_for_status()
            return reply.json()
        living=module('shop_checkout_guard')['active'](get('/api/inventory')['units'],now)
        trusted=module('shop_alternative_scope')
        labels=trusted['requested_missing'](text,living,items,matcher,choose)
        if not labels:return {}
        subject='·'.join(labels)
        batchim=ord(subject[-1])-0xAC00
        lead=subject+('은' if 0<=batchim<=11171 and batchim%28 else '는')+' 지금 없어요.'
        if (root/'stockout-57-policy.json').is_file():
            return {} if prior else {'reply':lead,'state':'input_required'}
        holds=read(root/'checkout-reservations.json',{})
        from_card=rank['preference_stock'](living,card,matcher,now,payment['permitted'])
        possible=[u for u in from_card if holds.get(u['unit'],{}).get('until',0)<=now
                  or holds[u['unit']].get('task')==task]
        choices=rank['candidates'](possible,card,fallback,text,excluded)
        if prior and not choices:return {}
        if not choices:return {'reply':lead,'state':'input_required'}
        fee=get('/api/chain')
        fees={'market_fee_bps':int(fee['market_fee_bps']),'network_fee_credits':(int(fee['network_fee_credits'])+1)//2,'now':now}
        sold=set(read(root/'market-sold-skus.json',{}).get('skus') or [])
        book=read(root/'prices.json',{})
        parsed=matcher['parse']({'text':text},{},{},now)
        req={'qty':1,'text':'다른 판매 가능 식품 한 개씩','trusted_groups':True}
        if type(parsed.get('budget')) is int:
            if prior:return {}
            req['budget']=parsed['budget']
        for name in ('need_hours','deadline'):
            if parsed.get(name) is not None:req[name]=parsed[name]
        selected={}
        identities=set()
        spent=0
        for u in choices:
            if u['sku'] in selected or not policy['allowed'](u,req,now):continue
            q=policy['final_price'](u,req,book,fees,pricing['price'],bargain['decide'],None,sold)
            amount=q.get('price') if q else None
            if type(amount) is not int or type(req.get('budget')) is int and spent+amount>req['budget']:continue
            selected[u['sku']]=u
            identities.add(u['unit'])
            spent+=amount
            if len(selected)==(1 if prior else 2):break
        if not selected:return {} if prior else {'reply':lead,'state':'input_required'}
        req['scope']={'groups':[[sku] for sku in selected]}
        allowed=policy['allowed']
        rec_policy={**policy,'allowed':lambda u,r,ts:u['unit'] in identities and allowed(u,{k:v for k,v in r.items() if k!='grade'},ts)}
        result=fulfill['issue'](kit,task,req,list(selected.values()),book,None,now,root,get,rec_policy,pricing['price'],bargain['decide'])
        issued=result.get('data') or {}
        if not issued.get('checkout_jwts'):return {} if prior else {'reply':lead,'state':'input_required'}
        trusted['grant'](root,task,text,issued,list(selected.values()),now)
        note='현재 살 수 있는 추천 품목입니다.\n'+'\n'.join(result['lines'])
        if prior:
            return {**existing,'reply':str(existing.get('reply') or '')+'\n'+note,
                    'data':{**prior_data,'checkout_jwts':[*prior,*issued['checkout_jwts']]}}
        return {'reply':lead+'\n'+note,'state':'input_required','data':issued}



def task_exclusions(root,task,now):
    return module('shop_alternative_scope')['task_exclusions'](root,task,now)


def run(args,kit):
    return {'mode':'verified inventory recommendations for confirmed missing items'}
