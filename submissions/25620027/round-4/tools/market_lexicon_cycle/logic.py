import json, math, sqlite3, runpy, unicodedata
from collections import defaultdict
from contextlib import closing
from pathlib import Path

def norm(s): return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def key(x): return isinstance(x,str) and bool(x.strip())
def read(path): return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2))

def jsonl_records(path):
    with path.open() as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def delivered_quotes(root, lo, end):
    indexed = {}
    for item in jsonl_records(root/'checkout-index.jsonl'):
        key = str(item.get('digest') or '').removeprefix('0x').lower()
        sku, unit = item.get('sku') or item.get('item'), item.get('unit')
        if key and sku and unit:
            indexed[key] = (sku, unit, item.get('grade'))
    found = {}
    for row in jsonl_records(root/'checkout-delivery-audit.jsonl'):
        timestamp, task = row.get('ts'), row.get('task')
        if (row.get('result') != 'ok' or not task or type(timestamp) not in (int, float)
                or not lo <= timestamp < end):
            continue
        for value in row.get('digests', ()):
            key = str(value).removeprefix('0x').lower()
            if key not in indexed:
                continue
            sku, unit, grade = indexed[key]
            answer = {'ts': timestamp, 'kind': 'quote', 'task': task,
                      'sku': sku, 'unit': unit, 'grade': grade}
            if key not in found or timestamp < found[key]['ts']:
                found[key] = answer
    return list(found.values())


def settled_events(path, lo, now):
    with read(path) as db:
        db.row_factory = sqlite3.Row
        cols = {r[1] for r in db.execute('PRAGMA table_info(events)')}
        if not {'kind', 'ts'} <= cols:
            return
        for row in db.execute("SELECT * FROM events WHERE kind='sale' AND ts BETWEEN ? AND ?", (lo, now)):
            event = dict(row)
            if not {'task', 'unit', 'sku'} <= cols:
                parts = (event.get('id') or '').split(':', 2)
                if len(parts) != 3 or parts[0] != 'ledger' or not parts[1].isdigit():
                    continue
                event.update(unit=parts[2], sku=event.get('ref'))
            yield event


def cycle(root,now,facts,update):
    root=Path(root); out={'disable_candidates':[],'lexicon_disable':[]}
    paths=[root/p for p in ('alias-visits.sqlite3','trades.sqlite3','lexicon.json','catalog_index.json')]
    if facts.get('ledger_synced') is not True or not all(p.is_file() for p in paths): return out
    if type(now) not in (float,int) or not math.isfinite(now): return out
    lo=now-21600
    aliases=json.loads(paths[2].read_text())['aliases']; items=json.loads(paths[3].read_text())['items']
    if isinstance(items,list): items={i['sku']:i for i in items}
    def cat(s): return items.get(s,{}).get('category')
    groups=defaultdict(dict); duplicates=set(); category=defaultdict(set)
    with read(paths[0]) as db:
        for t,x,s,at in db.execute('SELECT task,expression,sku,at FROM visits WHERE at BETWEEN ? AND ?',(lo,now)):
            if not all(map(key,(t,x,s))): continue
            x=norm(x); a=aliases.get(x); c=cat(s)
            if c: category[c].add(t)
            if not a or a.get('active') is not True or a.get('sku')!=s or not c: continue
            k=(x,s,c)
            if t in groups[k]: duplicates.add((k,t))
            groups[k][t]=at
    if not groups: return out
    owners=defaultdict(set); sales=defaultdict(list); quotes=[]
    if facts.get('events') is not None:
        events = facts['events']
    else:
        events = [*delivered_quotes(root, lo - 600, now + 1), *settled_events(paths[1], lo, now)]
    for e in events:
        if not isinstance(e,dict): continue
        ts=e.get('ts'); t=e.get('task'); u=e.get('unit'); s=e.get('sku')
        if type(ts) not in (int,float) or not math.isfinite(ts) or ts>now or not key(s): continue
        if e.get('kind')=='sale' and ts>=lo and key(u): sales[u,s].append(ts)
        if e.get('kind')=='quote' and key(t):
            if key(u): owners[u,s].add(t)
            if ts>=lo: quotes.append((t,u if key(u) else None,s,e.get('category') or cat(s),ts))
    bought=set(); category_sale=defaultdict(set); uncertain=set(); uncertain_category=defaultdict(set)
    for t,u,s,c,ts in quotes:
        if c: category[c].add(t)
        if not any(at>=ts for at in sales[u,s]): continue
        if owners[u,s]!={t}:
            uncertain.add((t,s))
            if c: uncertain_category[c].add(t)
        else:
            bought.add((t,s))
            if c: category_sale[c].add(t)
    for k,visits in sorted(groups.items()):
        x,sku,c=k; valid={t:at for t,at in visits.items() if (k,t) not in duplicates}
        other=category[c]-set(visits)
        if any((t,sku) in uncertain and (t,sku) not in bought for t in valid): continue
        if (other & uncertain_category[c])-category_sale[c]: continue
        n=len(other); s=len(other & category_sale[c])
        v=[{'task_id':t,'at':at,'sold':(t,sku) in bought} for t,at in sorted(valid.items())]
        if len(v)<5 or not n or 2*sum(r['sold'] for r in v)*n>=s*len(v): continue
        row={'expression':x,'sku':sku,'reason':'최근 6시간 정산 전환율이 같은 범주의 다른 방문 대비 절반 미만','active':False,'evidence':{'visits':v,'category_visits':n,'category_sales':s}}
        out['disable_candidates'].append(row)
        try: result=update({'op':'update','candidates':[row]},root,now)
        except (ValueError,KeyError,TypeError,OSError): result={'error':'update_rejected'}
        out['lexicon_disable'].append({'expression':x,'outcome':result})
        if len(out['disable_candidates'])>=10: break
    return out

def run(args,kit):
    def update(a,r,n): return runpy.run_path('tools/lexicon_update/logic.py')['update'](a,r,n)
    try: return cycle(Path('state'),args['now'],args['facts'],update)
    except (sqlite3.Error,ValueError,OSError,KeyError,TypeError): return {'disable_candidates':[],'lexicon_disable':[],'error':'state_unavailable'}
