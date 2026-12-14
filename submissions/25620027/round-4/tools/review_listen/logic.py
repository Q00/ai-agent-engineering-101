"""Record attributable review and stockout signals, without writing purchase targets."""
from collections import defaultdict
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
import time

HOUR = 3600
FLAG = 'review_listen_136'
MARKER = 'review-listen-136.json'
JOURNAL = 'review-signals.jsonl'
ALIASES = {
    'Gab7c8b3d': ('계란','달걀','닭알'),
    'G82c2dc86': ('자반고등어','고등어'),
    'G045659e8': ('손질 가자미 특대','가자미 특대','특대 가자미'),
    'G0d8316fb': ('두절 가자미','두절미'),
    'G02f9f99c': ('총각김치','알타리김치'),
    'G159be1f8': ('두부','실큰두부'),
    'G08f8a849': ('새청무',),
}
SHOP = re.compile(r'(?<![A-Za-z0-9_-])sungjinho(?![A-Za-z0-9_-])|성진호',re.I)
STOCKOUT = re.compile(r'품절|재고.{0,6}없|(?:없다|없었|없어서|없다고|없어요|없네요|없다는데|없었습니다)')
NO_CHECKOUT = re.compile(r'결제서.{0,18}(?:못\s*받|안\s*왔|없었|안\s*줘|안\s*나)')
RIVAL = re.compile(r'(?P<shop>[A-Za-z][A-Za-z0-9_-]{2,31})\s*(?:에서|에)\s*[^.!?\n]{0,45}?(?P<price>[0-9][0-9,]*)\s*(?:원|credits)',re.I)
CLAUSES = re.compile(r'(?<!\d)[.!?。]|[.!?。](?!\d)|\n')


def pseudonym(name):
    value=name.casefold().strip() if isinstance(name,str) else ''
    return sha256(('review-136:'+value).encode()).hexdigest() if value else None


def ts(row):
    stamp=row.get('ts')
    return int(stamp) if type(stamp) in (int,float) and stamp>0 else None


def sku_names(text,catalog):
    compact=re.sub(r'\s+','',text.casefold())
    explicit={key for key in catalog if key.casefold() in compact}
    if explicit:
        return explicit
    matches=set()
    for key,item in catalog.items():
        if not isinstance(item,dict):
            continue
        labels=[*ALIASES.get(key,()),item.get('name','')]
        if any(len(label)>1 and re.sub(r'\s+','',label.casefold()) in compact
               for label in labels if isinstance(label,str)):
            matches.add(key)
    return matches


def forum_events(row,catalog,known_rivals):
    if row.get('role') not in ('buyer','customer','house'):
        return []
    text=row.get('body') or row.get('text') or ''
    if not isinstance(text,str) or not SHOP.search(text):
        return []
    buyer=pseudonym(row.get('author') or row.get('name') or row.get('from'))
    stamp=ts(row)
    if buyer is None or stamp is None or type(row.get('id')) is not int:
        return []
    parts=[part.strip() for part in CLAUSES.split(text) if part.strip()]
    result=[]
    for i,part in enumerate(parts):
        our_mention=SHOP.search(part)
        if not our_mention:
            continue
        candidates=sku_names(part,catalog)
        if not candidates and i:
            candidates=sku_names(parts[i-1],catalog)
        if len(candidates)!=1:
            continue
        sku=next(iter(candidates))
        rival_here=RIVAL.search(part,our_mention.end())
        before_rival=part[:rival_here.start()] if rival_here else part
        why=('no_checkout' if NO_CHECKOUT.search(before_rival) else
             'stockout' if STOCKOUT.search(before_rival) else None)
        if why is None:
            continue
        event={'ts':stamp,'buyer':buyer,'sku':sku,'kind':why,'source':'forum','post_id':row['id']}
        rival=RIVAL.search(' '.join(parts[i:i+2]),our_mention.end())
        if rival and rival['shop'].casefold() in known_rivals and rival['shop'].casefold()!='sungjinho':
            event.update(rival=rival['shop'].casefold(),rival_price=int(rival['price'].replace(',','')))
        result.append(event)
    return result


def inquiry_event(row,catalog):
    text=row.get('reply') or ''
    # The structured status accompanies real shopper responses and excludes info-only checkouts.
    if row.get('status')!='unavailable' or not isinstance(text,str) or not STOCKOUT.search(text):
        return None
    if row.get('reason') in ('reserved','conditions','grade_price_order'):
        return None
    named={key for key in row.get('named_skus',()) if key in catalog}
    if len(named)!=1:
        return None
    buyer=pseudonym(row.get('customer'))
    stamp=ts(row)
    if buyer is None or stamp is None:
        return None
    return {'ts':stamp,'buyer':buyer,'sku':next(iter(named)),'kind':'stockout','source':'inquiry'}


def scan(posts,inquiries,catalog,rivals,start,end):
    filtered=[e for row in posts if (stamp:=ts(row)) and start<=stamp<end
              for e in forum_events(row,catalog,rivals)]
    filtered.extend(event for row in inquiries if (stamp:=ts(row)) and start<=stamp<end
                    and (event:=inquiry_event(row,catalog)) is not None)
    return sorted(filtered,key=lambda row:(row['ts'],row['sku'],row['buyer'],row['source']))


def summarize(events):
    buyers=defaultdict(set)
    counts=defaultdict(lambda:defaultdict(int))
    for row in events:
        if row['kind']=='stockout':
            buyers[row['sku']].add(row['buyer'])
        counts[row['sku']][row['kind']]+=1
        if row.get('rival'):
            counts[row['sku']]['other_shop_purchase']+=1
    return {sku:{**freq,'unique_stockout_buyers':len(buyers[sku])} for sku,freq in counts.items()}


def read_jsonl(path):
    if not path.is_file():
        return []
    with path.open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def review_threshold(root):
    marker=(root/MARKER).is_file()
    if not marker:
        return None
    ledger=root/'strategy-flags.json'
    if not ledger.is_file():
        return 3
    try:
        row=json.loads(ledger.read_bytes())['flags'][FLAG]
        value=row['value']['min_signals']
        expected={MARKER:sha256((root/MARKER).read_bytes()).hexdigest()}
        if row.get('on') is True and row.get('locked') is False and row.get('marker_sha256')==expected:
            return value if type(value) is int and 2<=value<=4 else None
    except (OSError,ValueError,KeyError,TypeError):
        return None
    return None


def write_frame(root,data):
    with (root/'review-signals-136.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        journal=root/JOURNAL
        if any(v.get('end')==data['end'] and v.get('complete') for v in read_jsonl(journal)):
            return False
        with journal.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(data,ensure_ascii=False,sort_keys=True)+'\n')
        return True


def run(args,kit):
    root=Path('state')
    minimum=review_threshold(root)
    if minimum is None:
        return {'state':'off'}
    end=args.get('end')
    if type(end) is not int or end%HOUR or not 0<=int(time.time())-end<=HOUR:
        return {'state':'invalid_window'}
    catalog=json.loads((root/'catalog_index.json').read_bytes())['items']
    posts=args.get('posts')
    if not isinstance(posts,list) or not all(isinstance(row,dict) for row in posts):
        return {'state':'invalid_forum'}
    inquiries=read_jsonl(root/'customer-inquiries.jsonl')
    start=end-HOUR
    marks=[stamp for row in inquiries if (stamp:=ts(row))]
    ready=bool(args.get('forum_complete') is True and marks and min(marks)<=start and max(marks)>=end)
    events=scan(posts,inquiries,catalog,set(args.get('known_rivals',())),start,end)
    frame={'start':start,'end':end,'complete':ready,'min_signals':minimum,'events':events,
           'summary':summarize(events)}
    return {'state':'recorded' if write_frame(root,frame) else 'already_recorded',
            'complete':ready,'summary':frame['summary']}
