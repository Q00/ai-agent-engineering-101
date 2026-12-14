import runpy
import fcntl,json,re,time
from collections import Counter,defaultdict
from pathlib import Path

import httpx

MARK=re.compile(r'^\[(?:최근 \d+시간 거래 1위|\d{2}~\d{2}시 [^\[\]\n]{1,28} 1위)\]\s*')
COUNT=re.compile(r'^진열 \d+종(?:[.· ]+|$)')
CTA='여러 품목을 한 번에 말씀하시면 품목마다 결제서를 드립니다.'
OLD_CTA='품목만 말씀하시면 바로 결제서 드립니다.'
NEW_CTA='찾는 품목과 등급을 말씀하시면 재고와 값을 확인해 서명된 결제서를 드립니다.'
CARD_COPY='card-copy-110.json'
STOCK_LINE='지금 살 수 있는 식품: '

def norm(s):return str(s or '').strip().casefold().rstrip('/')

def settlements(rows,own,shops):
    claims=defaultdict(set)
    claims[norm(own)].add(norm(own))
    for row in shops:
        name,url=norm(row.get('name')),norm(row.get('url'))
        if name:
            claims[name].add(name)
            if url:claims[url].add(name)
    suppliers=defaultdict(set)
    for row in rows:
        if row.get('round')!=4:continue
        d=row['data'];kind=row.get('kind')
        if kind=='join' and d.get('role')=='shop' and d.get('url') and d.get('name'):
            name=norm(d['name'])
            claims[norm(d['url'])].add(name);claims[name].add(name)
        if kind=='supply' and d.get('shop') and isinstance(d.get('units'),list):
            for unit in d['units']:
                if isinstance(unit,str):suppliers[unit].add(norm(d['shop']))
    seen=set()
    for row in rows:
        if row.get('round')!=4 or row.get('kind')!='settle' or row['seq'] in seen:continue
        seen.add(row['seq'])
        d=row['data'];owners=claims[norm(d.get('shop'))];supplier=suppliers[d.get('unit')]
        if len(owners)==1 and (not supplier or supplier==owners):shop=next(iter(owners))
        elif len(supplier)==1 and (not owners or supplier<=owners):shop=next(iter(supplier))
        else:shop='?'
        yield row['ts'],shop,norm(d.get('sku'))

def count_result(values,our_name,extra_unknown=0):
    other=max((n for shop,n in values.items() if shop not in (our_name,'?')),default=0)
    unknown=values.get('?',0)+extra_unknown
    own=values.get(our_name,0)
    return own,other,unknown,own>=2 and own>other+unknown

def expanded(rows,own,shops,end):
    us=norm(own)
    starts=[r['ts'] for r in rows if r.get('round')==4 and r['ts']<end]
    oldest=int(min(starts,default=end-3600))//3600*3600
    hourly=defaultdict(Counter)
    for ts,shop,sku in settlements(rows,own,shops):
        if oldest<=ts<end:
            hourly[int(ts)//3600*3600][shop]+=1
    aggregate=Counter()
    report={'start':end-3600,'end':end,'text':None,'value':None,'checked':[]}
    for start in range(end-3600,oldest-1,-3600):
        aggregate.update(hourly[start])
        own_count,runner_up,unknown,won=count_result(aggregate,us)
        report['checked'].append({'start':start,'own':own_count,'runner_up':runner_up,'unresolved':unknown})
        if won:
            duration=(end-start)//3600
            report.update(start=start,text=f'[최근 {duration}시간 거래 1위]',value=own_count,
                          own_settles=own_count,runner_up=runner_up,unresolved_settles=unknown,
                          total_settles=sum(aggregate.values()))
    return report

def summaries(rows,own,shops,catalog,start,end):
    data=expanded([r for r in rows if r['kind']!='settle' or start<=r['ts']<end],own,shops,end)
    label=data.get('text')
    return ((label[1:-1],data['value']) if label else None,
            data.get('own_settles',0),data.get('total_settles',0),data.get('unresolved_settles',0))

def read(path,fallback):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return fallback

def full_history(fetch):
    fetch=sealed()['ledger_get'](fetch,Path('state'))
    cursor=0;rows=[]
    for _ in range(120):
        batch=fetch('/api/ledger?after='+str(cursor))
        if not isinstance(batch,list):raise ValueError('invalid ledger page')
        for row in batch:
            if row['seq']<=cursor:raise ValueError('ledger cursor did not advance')
            cursor=row['seq']
            rows.append(row)
        if len(batch)<500:return rows
    raise ValueError('incomplete ledger')

def save(path,data,temporary=None):
    stage=path.with_name(temporary) if temporary else path.with_suffix('.tmp')
    stage.write_text(json.dumps(data,ensure_ascii=False)+'\n')
    stage.replace(path)

def stocked_skus(inventory,now):
    return len({u['sku'].casefold() for u in inventory['units']
                if isinstance(u,dict) and isinstance(u.get('sku'),str) and u.get('unit')
                and u.get('grade') in ('A','B','C') and u.get('status','stock')=='stock'
                and ((u.get('kind')!='food' and u.get('expires_at') is None)
                     or type(u.get('expires_at')) in (int,float) and u['expires_at']>now)})

def live_count(root,now):
    snapshot=read(root/'forum-card-inventory.json',{})
    value,stamp=snapshot.get('count'),snapshot.get('at')
    return value if type(value) is int and type(stamp) in (int,float) and 0<=now-stamp<=120 else None

def headline(kit,client,now,root=Path('state'),recount=False):
    end=int(now)//3600*3600;path=root/'forum-hour-rank.json'
    with (root/'forum-hour-rank.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        report=read(path,{})
        if report.get('end')!=end or report.get('alias_version')!=4:
            report={'start':end-3600,'end':end,'text':None,'alias_version':4}
            try:
                def fetch(uri):
                    response=client.get(uri);response.raise_for_status();return response.json()
                rows=full_history(fetch)
                shops=fetch('/api/shops')['shops']
                report.update(expanded(rows,kit.name,[*shops,{'name':kit.name,'url':kit.shop_url}],end))
            except (OSError,httpx.HTTPError,ValueError,TypeError,KeyError,IndexError) as error:
                report['error']=type(error).__name__
            save(path,report)
        count=live_count(root,now)
        if count is None:
            try:
                stock=client.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
                stock.raise_for_status()
                count=stocked_skus(stock.json(),now)
                save(root/'forum-card-inventory.json',{'at':now,'count':count})
            except (OSError,httpx.HTTPError,ValueError,TypeError,KeyError):
                count=None
        decorate(root.parent/'card.json',report.get('text'),'card.tmp',count,root,now)
        return {**report,'stocked_skus':count}

def current(root,now):
    report=read(root/'forum-hour-rank.json',{})
    value=report.get('text')
    end=int(now)//3600*3600
    return value if report.get('end')==end and isinstance(value,str) and MARK.fullmatch(value) else None

def card_text(text,banner,count=None,root=Path('state'),*,lead=None):
    if count is None:count=live_count(Path('state'),time.time())
    setting=read(root/'owner-card-lead-1206.json',{})
    if setting.get('enabled') is True:
        return setting['copy'][:300]
    enabled=strategy_on(root,'card_110',CARD_COPY)
    previous_lead=re.match(r'^오늘의 쌀·차: [^.\n]+\.',text.strip())
    if lead is None:
        lead=previous_lead.group() if previous_lead else ''
    clean=text.strip()[previous_lead.end():].lstrip() if previous_lead else text.strip()
    rest=COUNT.sub('',MARK.sub('',clean))
    for sentence in (CTA,OLD_CTA,NEW_CTA):
        rest=rest.replace(sentence,'')
    rest=rest.strip()
    header=' '.join(s for s in (lead,banner,f'진열 {count}종.' if count is not None else None,
                               NEW_CTA if enabled else CTA) if s)
    if enabled:
        before,stock_label,tail=rest.partition(STOCK_LINE)
        names,stop,after=tail.partition('. ')
        stock=stock_label+names+stop.rstrip()
        if stock_label and len(header)+1+len(before)+len(stock)>300:
            rest=' '.join(part for part in (stock,before.strip(),after.strip()) if part)
    description=(header+(' '+rest if rest else ''))[:300]
    return description.rstrip() if enabled else description

def decorate(path,banner,temporary=None,count=None,root=None,now=None):
    if not path.is_file():return False
    previous=read(path,{})
    text=previous.get('description')
    if not isinstance(text,str):return False
    if count is None and root is not None:count=live_count(root,now)
    revised=card_text(text,banner,count,root if root is not None else Path('state'))
    if revised==text:return False
    save(path,{**previous,'description':revised},temporary)
    return True

def run(args,kit):
    with httpx.Client(base_url=kit.market,timeout=6,follow_redirects=False,trust_env=False) as client:
        return headline(kit,client,time.time(),recount=args.get('op')=='recount')


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()
