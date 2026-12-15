import datetime as dt, fcntl, json, sys, time
from pathlib import Path
from runpy import run_path
from qs_forum_gate import send

root=Path('/home/user/student/AX')
ops=root/'ai-agent-engineering-101-round4/submissions/25512082/round-4'
sys.path.insert(0,str(ops/'runtime/v5.2'))
import market_kit as mk
state=root/'quick_shelf_forum_promo_state.json'
lock=state.with_suffix('.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
base='https://market.ourolabs.ai'
market=mk.Market(base,Path('/home/user/.ax-round4-owner').read_text().strip())
key=mk.load_key(ops/'shop_wallet.key')
post=run_path(str(ops/'tools/forum_post/logic.py'))['run']
class Kit:
    def token(self,role):return market.token[role]
kit=Kit();kit.market=base
interval=3600
preferred=('u-6e66529aa1a5','u-b902ef17cf33','u-4d632ff7c55c','u-2d67ac18dbc7')
def get(path):
    return market.c.get(base+path,timeout=10).raise_for_status().json()
def save(s):
    p=state.with_suffix('.tmp');p.write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n');p.replace(state)
def stamp(t):
    return dt.datetime.fromtimestamp(t,dt.timezone(dt.timedelta(hours=9))).strftime('%m/%d %H:%M KST')
def product_icon(name):
    icons = (
        ('🍚', ('볶음밥', '컵밥', '비빔밥')),
        ('🥬', ('김치', '쌈채소')),
        ('💧', ('생수',)),
        ('🌾', ('현미', '백미', '햅쌀', '새청무')),
        ('🥚', ('계란', '유정란')),
        ('🥩', ('삼겹살', '돼지고기', '소고기')),
        ('🐟', ('멸치', '고등어', '생선')),
        ('🥛', ('우유', '요거트')),
        ('🍜', ('칼국수', '라면', '국수')),
        ('🍵', ('둥굴레차', '녹차')),
        ('🧺', ('세탁',)),
        ('🪥', ('칫솔', '치약')),
    )
    return next((icon for icon, terms in icons if any(term in name for term in terms)), '📦')

def advertise(urgent=False):
    shop=next((x for x in get('/api/shops')['shops'] if x['name']=='quick_shelf'),None)
    if not shop or shop['pubkey'].lower()!=key.address.lower():raise ValueError('shop identity')
    market.join('shop','quick_shelf',key,shop['url'],tries=1)
    inventory={x['unit']:x for x in market.call('GET','/api/inventory','shop').raise_for_status().json()['units']}
    ledger=json.loads((ops/'reservation-state.json').read_text())
    blocked=set(ledger['units'])|set(ledger.get('blocked',{}))
    for name in ('offers.json','offers.archive.json'):
        blocked.update(json.loads((ops/name).read_text()))
    card=market.c.get(shop['url'].rstrip('/')+'/.well-known/agent-card.json',timeout=10).raise_for_status().json()['products']
    rows=[]
    for c in card:
        unit=c.get('unit'); item=inventory.get(unit)
        if not item or unit in blocked or c.get('quantity')!=1 or type(c.get('price')) is not int or c['price']<=0:continue
        if any(c.get(k)!=item.get(k) for k in ('sku','grade')):continue
        expiry=item.get('expires_at')
        if expiry is not None and expiry-3600<=time.time():continue
        rows.append((c,expiry))
    if urgent:
        rows=[(c,e) for c,e in rows if e is not None and 0 < e-3600-time.time() <= 86400]
    if not rows:return {'status':'no_urgent_stock' if urgent else 'no_sellable_stock'}
    has_urgent=any(e is not None and 0 < e-3600-time.time() <= 86400 for _,e in rows)
    rows.sort(key=lambda row:(preferred.index(row[0]['unit']) if row[0]['unit'] in preferred else len(preferred),row[0]['price']))
    prices=[p['price'] for p,_ in rows]
    now=time.time()
    intro=f'행복을 드리는 quick_shelf 입니다! 현재 재고 상품입니다.\n\nquick_shelf 실재고 안내 ({stamp(now)})\n판매가 범위 {min(prices):,}~{max(prices):,}크레딧'
    if urgent:
        rows.sort(key=lambda row:row[1])
        intro=f'⏰ quick_shelf 마감 임박 상품 ({stamp(now)})'
    lines=[]
    for product, expiry in rows:
        line=f'{product_icon(product["name"])} {product["name"]} / {product["grade"]}등급 / 1개 / {product["price"]:,}크레딧'
        if expiry:
            line+=f' / 소비기한 {stamp(expiry)}'
            if urgent:
                line+=f' / 결제서 발급 마감 {stamp(expiry-3600)}'
        lines.append(line)
    text='\n'.join([intro,*lines,'구매를 원하시면 quick_shelf에 상품명과 구매 수량을 알려주세요. 실재고와 예약 확인 후 서명된 결제서를 보내드립니다.'])
    head=get('/api/forum?role=shop&limit=1')
    cursor=head[-1]['id'] if head else 0
    result=send(post, {'text':text}, kit)
    if result['status']!=200:
        return {'status':'rejected','result':result}
    ident=result['body']['post']
    matches=get(f'/api/forum?since={max(cursor,ident-1)}&limit=10')
    verified=any(x['id']==ident and x['author']=='quick_shelf' and x['text']==text for x in matches)
    return {'status':'published' if verified else 'accepted_pending_public_verification','post':ident,'text':text,'has_urgent':has_urgent}
saved=json.loads(state.read_text()) if state.exists() else {}
scheduled=saved.get('next_at',time.time())
urgent_at=saved.get('urgent_at')
last_general=saved.get('last_general',saved.get('post'))
while True:
    target=min(scheduled,urgent_at) if urgent_at is not None else scheduled
    while time.time()<target:time.sleep(min(60,target-time.time()))
    urgent=urgent_at is not None and urgent_at<scheduled
    try: result=advertise(urgent)
    except (OSError,ValueError,KeyError,RuntimeError) as exc:result={'status':'check_failed','error':type(exc).__name__}
    now=time.time()
    response=result.get('result',{})
    wait=response.get('body',{}).get('wait')
    if urgent:
        urgent_at=None
        if response.get('status')==429 and isinstance(wait,(int,float)) and not saved.get('urgent_retry'):
            retry=now+max(1,wait)+5
            if retry<scheduled:
                urgent_at=retry
                result['urgent_retry']=True
    else:
        if response.get("status")==429 and isinstance(wait,(int,float)) and not saved.get("general_retry"):
            scheduled=now+max(1,wait)+5
            result["general_retry"]=True
        else:
            scheduled=now+interval
        urgent_at=None
        if result.get('post'):last_general=result['post']
        if result['status']=='published' and result['has_urgent']:
            urgent_at=now+305
    result.update(checked_at=stamp(now),next_at=scheduled,next_at_kst=stamp(scheduled),
                  urgent_at=urgent_at,last_general=last_general,post_type='urgent' if urgent else 'general')
    save(result)
    saved=result
    print(json.dumps(result,ensure_ascii=False),flush=True)
