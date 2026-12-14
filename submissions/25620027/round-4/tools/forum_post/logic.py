import fcntl,re,runpy,time
from collections import Counter
from pathlib import Path
import httpx

ROOT=Path('state')
SKU=re.compile(r'G[0-9a-f]{8}',re.I)
ASK=re.compile(r'찾|구하|필요|있나요|있습니까|파시|살 수|사고 싶|추천|재고')
STOP=re.compile(r'환불|사기|고장|미수령|못\s*받|보냈는데|결제했|정산|이미 샀|싫어요|비추천|안 살')
TV='G7f82f04e'
TOFU='G5c96ee78'
PURPOSE={'ask':'말씀만 하세요','grade':'등급과 기한은 그대로',
         'next':'없는 것은 다음 장에 들여놓습니다','afterpay':'결제 뒤 문제는 확인하고 환불'}
CARD_COPY=ROOT/'card-copy-110.json'
VERSION=re.compile(r'^version:[ \t]*([1-9][0-9]*)[ \t]*$',re.M)
CARD_SKILLS=(
    ('ask','문의 이해','shop_handler','말씀하신 품목·등급·기한을 그대로 알아듣습니다'),
    ('checkout','결제서','shop_checkout_intent_filter',
     '가게 지갑으로 서명한 결제서를 드립니다. 등급·기한·값은 결제서에 그대로 적힙니다.'),
    ('price','가격','shop_quote','시장 인증 등급·남은 기한에 맞춘 가격'),
    ('restock','입고','restock_directed','찾으셨는데 없던 품목을 다음 장에 들여놓습니다'),
    ('forum','알림','forum_post','지금 살 수 있는 품목과 가격을 포럼에 알립니다'),
    ('refund','환불','refund_watch','결제 뒤 문제는 주문·송금 기록을 확인하고 환불합니다'),
)

def sources(name):
    if name in ('forum_front_copy', 'forum_stock_copy', 'forum_delivery',
                'forum_hour_rank', 'forum_checkout_prices'):
        return runpy.run_path('tools/forum_front_kernel/logic.py')['part'](name)
    return runpy.run_path(f'tools/{name}/logic.py')

def active(inventory,now):
    rows={}
    for u in inventory['units']:
        v=u.get('expires_at')
        if not u.get('unit') or not SKU.fullmatch(str(u.get('sku') or '')):continue
        if u.get('status','stock')!='stock' or u.get('grade') not in ('A','B','C'):continue
        if (v is None and u.get('kind')=='food') or (v is not None and v<=now):continue
        rows.setdefault(u['unit'],u)
    return list(rows.values())

def priced(units,chain,owners,prices,quote,now):
    index={(x.get('sku'),x.get('grade')):x.get('price') for x in owners if isinstance(x,dict)}
    fees={'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2,'now':now}
    rows=[]
    holds=(sources('forum_delivery')['read'](ROOT/'checkout-reservations.json',{})
           if any(u.get('sku')=='G4e4eabdb' for u in units) else {})
    for u in units:
        if u.get('sku')=='G4e4eabdb' and (not u.get('cert') or holds.get(u['unit'],{}).get('until',0)>now):
            continue
        food=u.get('kind')=='food'
        if food and u['expires_at']-now<=3600:continue
        q=quote({**u,'food':food},{},fees,None,True)
        if q.get('grade_eligible') is False or not 0<q['floor']<=q['price']<=u['list_price']:continue
        ref=prices.get('values',{}).get(TOFU,{}).get(u['grade'],{})
        median=ref.get('median_credits')
        if u['sku']==TOFU and 0<=now-prices.get('updated_at',0)<=1200 and ref.get('window_hours')==6:
            if type(median) in (float,int) and median>0 and q['price']>1.2*median:continue
        rows.append({**u,**q,'owner_price':index.get((u['sku'],u['grade']))})
    return rows

def buyer_reply(posts,rows,name,now,match,label,pair=None):
    answered={x.get('thread') for x in posts if x.get('author')==name and x.get('role')=='shop'}
    pool=[u for u in rows if u['grade'] in ('A','B')]
    for p in sorted(posts,key=lambda x:x.get('ts',0)):
        if p.get('role')!='buyer' or p.get('thread') or p['id'] in answered or not 0<=now-p['ts']<300:continue
        text=p.get('text','')
        exact={s.lower() for s in SKU.findall(text)}
        if STOP.search(text) or not ASK.search(text):continue
        if exact:row=next((u for u in pool if u['sku'].lower() in exact),None)
        else:
            m=match['analyze'](text)
            row=next((u for x in m['items'] if (u:=match['pick'](pool,x,m['household']))),None)
        if row:
            if pair:return pair(row,pool),p['id']
            return f"찾으시는 것 SUNGJINHO에 있습니다: {label(row)}({row['sku']}) {row['grade']}등급 {row['price']:,}원.",p['id']
    return None

def card_skills():
    if not (strategy_on(ROOT,'card_110','card-copy-110.json') if (ROOT/'strategy-flags.json').is_file() else CARD_COPY.is_file()):
        return [{'id':key,'name':text,'description':text} for key,text in PURPOSE.items()]
    skills=[]
    for key,label,tool,description in CARD_SKILLS:
        name=f'{label} {tool}'
        try:
            permission=(Path('tools')/tool/'permission.yml').read_text(encoding='utf-8')
        except (OSError,UnicodeError):
            permission=''
        if version:=VERSION.search(permission):
            name+=f' v{version[1]}'
        skills.append({'id':key,'name':name,'description':f'[직접 만든 도구] {description}'})
    return skills

def card(rows,rank,headline,label,read,save,now):
    prior=read(Path('card.json'),{})
    rank_counts=Counter()
    for key,entries in read(ROOT/'competitor-prices.json',{}).get('pairs',{}).items():
        rank_counts[key.split(':')[0]]+=sum(1 for ts,_ in entries if now-21600<=ts<=now)
    names=[]
    for u in sorted(rows,key=lambda u:(-rank_counts[u['sku']],u['sku'])):
        if u['kind']!='food' or u['grade']=='C':continue
        name=label(u)
        if name not in names and len(' · '.join([*names,name]))<=100:names.append(name)
    line=('지금 살 수 있는 식품: '+' · '.join(names)+'. ' if names else '')+'품목만 말씀하시면 바로 결제서 드립니다.'
    appliance=sources('forum_front_copy').get('appliance_line')
    fridge=appliance(rows) if appliance else None
    if fridge:line=fridge+'\n'+line
    result={**prior,'description':rank['card_text'](line,headline),
            'skills':card_skills()}
    if prior!=result:save(Path('card.json'),result)
    return {'updated':prior!=result,'description_head':result['description'],'units':len(rows)}

def festival(village,now):
    day=int(now)//3600
    next_day=day+1
    near=(next_day*3600-now)<=1080 and village.get('day')==day
    labels=[]
    if village.get('market_day') is True or (near and next_day%5==0):labels.append('장날')
    if village.get('payday') is True or (near and next_day%30==25):labels.append('월급날')
    return '·'.join(labels)

def operate(args,kit,c,now,layout,delivery,ranking):
    if args.get('op','heartbeat')=='heartbeat':args={**args,'op':'stock'}
    hooks=(ROOT,SKU,TV,sources,active,priced,buyer_reply,card,festival)
    return sources('forum_front_kernel')['operate'](args,kit,c,now,layout,delivery,ranking,hooks)


def run(args,kit):
    if kit.testing:return {'error':'use isolated fixture'}
    with (ROOT/'home-forum.lock').open('a') as lock,httpx.Client(base_url=kit.market,timeout=6,follow_redirects=False,trust_env=False) as c:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return operate(args,kit,c,time.time(),sources('forum_stock_copy'),sources('forum_delivery'),sources('forum_hour_rank'))


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()
