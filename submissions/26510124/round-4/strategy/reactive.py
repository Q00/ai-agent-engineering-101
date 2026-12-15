"""Local demand handoffs. Requests are interest, never money or owned inventory."""
import hashlib
import json
import re
from pathlib import Path

WINDOW = 6 * 3600


def read(path, default=None):
    try:
        if path.stat().st_size > 128_000_000: return default   # Same bound as strategy.observations.RAW_LIMIT.
        return json.loads(path.read_text())
    except (OSError, ValueError): return default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp'); tmp.write_text(json.dumps(data, ensure_ascii=False)); tmp.replace(path)


def capture(root, event, source):
    if event.kind != 'a2a' or not isinstance(source, str) or not source.startswith('https://'): return
    text = str(event.text or '')[:2000]
    if not text.strip(): return
    path = Path(root)/'.local/demand-inbox.json'
    rows = read(path, []) if not path.exists() else read(path)
    if not isinstance(rows, list): return  # Preserve damaged evidence, not silently reset it.
    sender = str(event.frm or '')[:200]
    fingerprint = hashlib.sha256((sender+'\n'+re.sub(r'\s+', '', text)).encode()).hexdigest()
    rows = [r for r in rows if 0 <= event.at-r['at'] <= WINDOW]
    if any(r['id'] == event.id or r.get('fingerprint') == fingerprint for r in rows): return
    rows.append({'id':event.id, 'at':event.at, 'text':text, 'source':source,
                 'conversation':str(event.task or event.id), 'fingerprint':fingerprint,
                 'origin':'received_a2a', 'identity_verified':False})
    save(path, rows[-256:])


def requests(root, now, source):
    """Include old successfully recorded inquiries, retaining their actual log timestamps."""
    root = Path(root); rows = read(root/'.local/demand-inbox.json', [])
    rows = rows if isinstance(rows, list) else []
    seen = {r.get('id') for r in rows}
    try:
        with (root/'logs/react.jsonl').open('rb') as f:
            f.seek(max(0, f.seek(0, 2)-2_000_000)); lines = f.read().decode('utf-8', errors='replace').splitlines()
        for line in lines:
            try: entry = json.loads(line)
            except ValueError: continue
            if entry.get('role') != 'shop' or entry.get('action') != 'shop_customer_record': continue
            at = entry.get('ts', 0)
            if not 0 <= now-at <= WINDOW: continue
            args = entry.get('args', {}); event = args.get('event_id'); text = args.get('text')
            result = entry.get('observation')
            if isinstance(result, str):
                try: result = json.loads(result)
                except ValueError: continue
            if (not isinstance(result, dict) or result.get('ok') is not True
                    or not isinstance(result.get('result'),dict) or result['result'].get('ok') is not True): continue
            if not isinstance(event, str) or not isinstance(text, str) or event in seen: continue
            # :pot/:pan are one conversation, never two independent repetitions of the same SKU.
            conversation = event.split(':')[0]
            if conversation in seen: continue
            seen.add(event)
            rows.append({'id':event,'conversation':conversation,'at':at,'text':text[:2000],
                         'source':source,'origin':'agent_recorded_inquiry','identity_verified':False})
    except OSError: pass
    return [r for r in rows if isinstance(r, dict) and 0 <= now-r.get('at', 0) <= WINDOW][-256:]


def catalog_candidates(text, catalog):
    """Bound model input using product/category words, not a fixed rice/egg shortlist."""
    normalized = re.sub(r'\s+', '', text).lower()
    stop = {'상품','가격','재고','문의','판매','상품명','용량','등급','상등급','국산','구매','세트','대용량','사용','필요','확인'}
    scored = []
    for sku, item in catalog.items():
        tokens = set(re.findall(r'[가-힣A-Za-z]{2,}', item.get('name','')+' '+item.get('category','').split('>')[-1]))-stop
        # Standalone one-syllable staples are real product names, not stop words.
        short = {t for t in ('쌀','김','물','빵','떡','햄','파','무')
                 if t in item.get('name','') and re.search(r'(?<![가-힣])'+t+r'(?=$|\s|[0-9]|은|이|을|도|좀|로)', text)}
        matches = [t for t in tokens if t.lower() in normalized] + list(short)
        score = 10000 if sku in text else sum(len(t)**2 for t in matches)
        if score: scored.append((score, sku, item))
    return [dict(item, sku=sku) for _,sku,item in sorted(scored,key=lambda x:(-x[0],x[1]))[:16]]


def repeated(root, now, catalog=None):
    """Revalidate model mappings against saved input; unknown/corrupt state gives no targets."""
    state = read(Path(root)/'.local/demand-agent.json', {})
    if not isinstance(state, dict): return []
    groups = {}
    for row in state.get('mapped', []):
        if not isinstance(row, dict) or not 0 <= now-row.get('at', 0) <= WINDOW: continue
        sku = row.get('sku'); text = row.get('text',''); excerpt = row.get('excerpt','')
        if (not sku or not excerpt or excerpt not in text or not row.get('conversation')
                or not str(row.get('source','')).startswith('https://') or row.get('payment_authorized') is not False): continue
        if catalog is not None and sku not in catalog: continue
        groups.setdefault(sku,{})[row['conversation']] = row
    result = []
    for sku, by_thread in groups.items():
        if len(by_thread) < 2: continue
        rows = sorted(by_thread.values(),key=lambda r:r['at'],reverse=True)
        result.append({'sku':sku,'request_count':len(rows),'last_at':rows[0]['at'],
                       'events':[r['id'] for r in rows], 'rows':rows, 'payment_authorized':False})
    return sorted(result,key=lambda r:(-r['request_count'],-r['last_at'],r['sku']))


def demand_signals(root, now, catalog):
    return [dict(event_id='reactive:'+r['id'],sku=g['sku'],kind='customer_request',at=r['at'],
                 source=r['source'],reactive=True,request_count=g['request_count'])
            for g in repeated(root,now,catalog) for r in g['rows']]


def arrivals(root, scan, journal, now):
    """Promote only confirmed acquisitions still present in fresh market inventory."""
    from strategy.buy_plan import enabled, signals
    wanted = ({r['sku']:{'request_count':max(1,r.get('request_count',0))} for r in signals(root,now)}
              if enabled(root) else {g['sku']:g for g in repeated(root,now)})
    purchases = read(Path(root)/'state/shop/purchases.json', {})
    if not isinstance(purchases,dict): return []
    confirmed = {u.get('unit') for p in purchases.values() if isinstance(p,dict) and p.get('status')=='confirmed'
                 for u in p.get('result',{}).get('units',[]) if isinstance(u,dict)}
    done = {p.get('unit_id') for p in journal.get('posts',[]) if p.get('stock_arrival')}
    return [dict(u,request_count=wanted[u['sku']]['request_count']) for u in scan.get('inventory',{}).get('units',[])
            if u.get('sku') in wanted and u.get('unit') in confirmed and u.get('unit') not in done]
