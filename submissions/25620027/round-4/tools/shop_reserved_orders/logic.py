import httpx
import fcntl,json,re,runpy
from contextlib import contextmanager

TV='G7f82f04e'
TV_NAME=re.compile(r'(?<![a-z0-9])(?:tv(?![a-z0-9])|티비|텔레비전|텔레비젼)|40\s*(?:인치|inch)|G7f82f04e',re.I)
NEG=re.compile(r'취소|(?:구매|주문)\s*(?:하지\s*않|안\s*해|안\s*할)|안\s*살|사지\s*않|필요\s*없')
NOTICE='11/26 04:56 판매 완료, 지금은 재입고 일정이 없습니다.'
PROMISE=re.compile(r'(?:다음|[0-9]{1,2}:[0-9]{2}|공급|입고|들여).{0,30}(?:들여|입고\s*(?:하겠|합니|후|해|확인|예정|가능)|예약)|예약.{0,25}(?:들여|기록|받|입고|말씀|원하)|(?:들여|입고(?:하|해))[^\n]{0,12}(?:겠|겠습니다|드리)',re.I)


def read(path,default):
    try:return json.loads(path.read_bytes())
    except FileNotFoundError:return default


@contextmanager
def book(root,write=False):
    path=root/'home-preorders-v2.json'
    if not write:
        yield read(path,{})
        return
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        rows=read(path,{})
        yield rows
        tmp=path.with_suffix('.new')
        tmp.write_text(json.dumps(rows,ensure_ascii=False)+'\n')
        tmp.replace(path)


def visible(unit,now):
    return (unit.get('status','stock')=='stock' and unit.get('grade') in ('A','B','C')
            and (unit.get('kind')!='food' or (unit.get('expires_at') or 0)>now))


def task_units(root,task,now):
    with book(root) as rows:
        return {u for r in rows.values() if r.get('task')==task and r.get('status')=='ready'
                and r['sku']!=TV and r['expires']>now for u in r.get('units',())}


def tv_reply(args,root,now):
    text=str(args.get('text') or '')
    mentions=[m for m in TV_NAME.finditer(text) if not re.match(
        r'\s*(?:은|는|을|를)?\s*(?:필요 없|말고|제외|안 살)',text[m.end():])]
    if not mentions:return None
    with (root/'tv-inquiries-20261126.jsonl').open('a',encoding='utf-8') as out:
        fcntl.flock(out,fcntl.LOCK_EX)
        out.write(json.dumps({'at':now,'sku':TV,'customer':str(args.get('claimed_from') or '')[:80],
                             'task':str(args.get('task_id') or '')[:100]},ensure_ascii=False)+'\n')
    return {'reply':NOTICE,'state':'input_required','defer':False}


SUPPLY_WORDS=re.compile(r'공급\s*창|다음\s*(?:장|입고)|주문\s*입고\s*목록|입고\s*(?:후보|예정|목록|약속)|들여[오놓넣]|예약\s*(?:가능|접수|권|원하|하시면|받|기록|등록)',re.I)
UNAVAILABLE=re.compile(r'지금\s*(?:은\s*)?(?:없습니다|품절(?:입니다)?)')
SKU=re.compile(r'G[0-9a-f]{8}',re.I)

WAITING_MESSAGE='지금은 다른 손님 결제 대기 중입니다.'
WAITING_WINDOW=re.compile(r'다음 공급 창 (?:[01]\d|2[0-3]):[0-5]\d \(한국시간\)|다음 공급 창 시각은 아직 확인되지 않았습니다\.')

def without_promise(text,waiting=False):
    lines=[]
    for line in text.splitlines():
        if waiting and WAITING_WINDOW.fullmatch(line.strip()):
            lines.append(line.strip())
            continue
        sentences=re.split(r'(?<=[.?!。])\s+',line)
        lines.extend(p for p in sentences if not (PROMISE.search(p) or SUPPLY_WORDS.search(p)))
    return '\n'.join(lines).strip()

def category_alternative(args,original,root,now,get,items,matcher):
    raw=str(args.get('text') or '')
    named={v.casefold() for v in SKU.findall(raw)}
    if not named:named={v.casefold() for v in SKU.findall(original) if SUPPLY_WORDS.search(original)}
    if named:
        candidates=[u for sku,u in items.items() if sku.casefold() in named]
    else:
        parsed=matcher['analyze'](raw)
        candidates=[u for u in items.values() if any(matcher['matches'](u,q) for q in parsed.get('items',[]))]
    cats={u.get('category') for u in candidates if u.get('category')}
    if len(cats)!=1:return ''
    unused={u.get('sku') for u in candidates}
    pool=[u for u in get('/api/inventory')['units'] if visible(u,now) and u.get('grade') in ('A','B')
          and u['sku'] not in unused and (items.get(u['sku'],{}).get('category') or u.get('category')) in cats]
    if not pool:return ''
    chain=get('/api/chain')
    price=runpy.run_path('tools/shop_quote/logic.py')['price']
    fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    for u in sorted(pool,key=lambda x:(x['grade'],x['sku'],x.get('expires_at') or float('inf'))):
        if u.get('kind')=='food' and (u.get('expires_at') or 0)<=now+1800:continue
        q=price(u,read(root/'prices.json',{}),fees,None,True)
        p=q.get('price')
        if type(p) is int and q.get('grade_eligible',True) and 0<q['floor']<=p<=u['list_price']:
            return f"같은 범주 대안: {u.get('name') or u['sku']} ({u['sku']}) · {u['grade']}등급 {p:,}원."
    return ''

def message(result,args,root,now,get,items,choose,matcher):
    tv=tv_reply(args,root,now)
    if tv:return tv
    if not isinstance(result,dict):return result
    if not result.get('reply'):
        if not re.search(r'품절|입고|예약|재고|G[0-9a-f]{8}',str(args.get('text') or ''),re.I):return result
        if result.get('defer'):
            result={**result,'reply':'지금 구매 가능한 재고를 확인하지 못했습니다.',
                    'defer':False,'state':'input_required'}
        else:return result
    policy=runpy.run_path('tools/shop_egg_policy/logic.py')
    try:result=policy['adjust'](result,args,get,root,now)
    except (OSError,httpx.HTTPError,KeyError,TypeError,ValueError):pass
    original=result.get('reply') or ''
    data=result.get('data') or {}
    waiting=(WAITING_MESSAGE in original.splitlines() and isinstance(data,dict)
             and any(isinstance(check,dict) and check.get('reason')=='reserved'
                     for check in data.get('inventory_checks') or []))
    reply=without_promise(original,waiting)
    has_checkout=isinstance(data,dict) and any(data.get(k) for k in ('checkout_jwt','checkout_jwts','inventory_preview'))
    absence=[line for line in reply.splitlines() if UNAVAILABLE.search(line)]
    if not has_checkout and (absence or not reply and SUPPLY_WORDS.search(original)):
        reply=reply or '지금 없습니다.'
        try:option=category_alternative(args,original,root,now,get,items,matcher) if len(absence)<=1 else ''
        except (OSError,httpx.HTTPError,KeyError,TypeError,ValueError):option=''
        if option:reply+='\n'+option
    if not reply:reply='지금 구매 가능한 재고를 확인하지 못했습니다.'
    return {**result,'reply':reply}


def run(args,kit):
    return {'new_reservations':False,'tv_restock':False,'reply':NOTICE}
