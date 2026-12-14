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


def read(path, default):
    try: return json.loads(path.read_bytes())
    except (OSError,ValueError): return default


def catalog(root):
    items=read(root/'catalog_index.json',{}).get('items') or {}
    return {k:{**r,'sku':k} for k,r in items.items() if isinstance(r,dict)}


def key(value):
    return str(value or '').rstrip('/').casefold()


def purpose(text):
    return next((pattern for phrase,pattern in PURPOSE if re.search(phrase,text)),None)


def preference_stock(rows,card,matcher,now,allowed):
    avoid=(card.get('comment') or {}).get('avoid') or []
    if isinstance(avoid,str):avoid=[avoid]
    for row in rows:
        if (row.get('grade') in ('A','B') and row.get('kind')=='food'
                and row.get('status','stock')=='stock' and type(row.get('expires_at')) in (int,float)
                and row['expires_at']>now+1800 and allowed(row,avoid,matcher,now)):
            yield row


def ranked_sales(values,aliases,now):
    counts=Counter()
    for row in values:
        if (isinstance(row,list) and len(row)==6 and type(row[1]) in (int,float) and now-86400<=row[1]<=now
                and row[3] in ('A','B') and key(row[5]) in aliases):
            counts[row[2]]+=1
    return [sku for sku,count in sorted(counts.items(),key=lambda kv:(-kv[1],kv[0]))]


def recent_popular(root,kit,now):
    snapshot=read(root/'price-ledger-window.json',{})
    old=snapshot.get('updated_at')
    events=snapshot.get('rows')
    if type(old) not in (int,float) or not 0<=now-old<=1800 or not isinstance(events,list):
        return []
    aliases=read(root/'competitor-prices.json',{}).get('own_aliases') or []
    return ranked_sales(events,{key(n) for n in [kit.name,kit.shop_url,*aliases]}-{''},now)


def candidates(rows,card,popular,text,blocked):
    if card:
        favorite=(card.get('comment') or {}).get('next_reco') or []
        ranked=list(dict.fromkeys([*(card.get('top3_skus') or []),*favorite]))
    else:ranked=list(dict.fromkeys(popular))
    rank={name:pos for pos,name in enumerate(ranked) if isinstance(name,str)}
    use=purpose(text)
    choices=[row for row in rows if row['sku'] in rank and row['sku'] not in blocked]
    return sorted(choices,key=lambda row:(bool(use and not re.search(use,str(row.get('category') or '')+' '+str(row.get('name') or ''))),
                                         rank[row['sku']],row['grade'],row['expires_at'],row['unit']))



def module(name):
    return runpy.run_path('tools/'+name+'/logic.py')


def handle(args,kit,root,now,original):
    text=str(args.get('text') or '')[:1500]
    if REFUND.search(text):return original()
    task=args.get('task_id')
    scope=module('shop_alternative_scope')
    matcher=module('shop_match')
    choose=module('shop_named_scope')['choose']
    items=scope['catalog'](root)
    blocked=scope['capture_declines'](root,task,text,args.get('history') or [],now,items,matcher,choose)
    answer=scope['clear_rejected'](original(),blocked,items)
    data=(answer or {}).get('data') or {}
    message=str((answer or {}).get('reply') or '')
    recent=bool(data.get('checkout_jwt') or data.get('checkout_jwts'))
    absent=any(row.get('reason')=='stockout' for row in (data.get('inventory_checks') or []) if isinstance(row,dict))
    if '다른 손님 결제 대기 중' in message or data.get('inventory_preview') or recent and not absent:return answer
    try:
        replacement=module('shop_reply_alternatives')['recommend'](args,kit,root,now,blocked,items,matcher,choose,answer)
    except (OSError,httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError):
        return answer
    return replacement or answer


def run(args,kit):
    return {'mode':'card and 24-hour settlement ranking'}
