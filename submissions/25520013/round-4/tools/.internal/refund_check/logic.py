import fcntl, gzip, json, os, time, httpx
from pathlib import Path
EX = 'https://explorer-testnet.maroo.io/blockscout/api/v2/addresses/'
SHOP = '0x3B9Ef39EdE16a79FE4dec3F9a476332Ab20a9047'; FEE = '0x1230f5e026d62ca6435d586b10e276d65a937270'; CUT = 1796094000
def rd(p, d):
    try: return json.load(open(p))
    except Exception: return d
def chain(addr, filt, since, fx):
    if 'chain' in fx: return [t for t in fx['chain'] if (t['to'] if filt == 'to' else t['from']).lower() == addr.lower()]
    out = []; q = {'filter': filt}
    for _ in range(8):
        j = httpx.get(EX + addr + '/transactions', params=q, timeout=20).json()
        for t in j.get('items', []):
            if not t.get('timestamp'): continue
            ts = time.mktime(time.strptime(t['timestamp'][:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone
            if ts < since: return out
            if t.get('result') == 'success': out.append({'hash': t['hash'], 'from': t['from']['hash'], 'to': (t.get('to') or {}).get('hash', ''), 'value': int(t['value']) // 10**15, 'ts': ts, 'input': t.get('raw_input', '')})
        q = j.get('next_page_params')
        if not q: break
        q['filter'] = filt
    return out


ARCH = Path('data/archive')
WEEK = 7 * 86400


def save_records(source, state, rows, now):
    path = Path('data') / (source + '.json')
    payload = json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode()
    before = path.stat().st_size if path.exists() else 0
    months = {}
    for row in rows:
        month = time.strftime('%Y-%m', time.gmtime(row[2]))
        months.setdefault(month, []).append(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
    moved_bytes = 0
    archive_bytes = 0
    with open(ARCH / '.archive.lock', 'ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for month, lines in sorted(months.items()):
            archive = ARCH / (month + '.jsonl.gz')
            old = archive.read_bytes() if archive.exists() else b''
            existing = set(gzip.decompress(old).decode().splitlines(keepends=True))
            fresh = [line for line in dict.fromkeys(lines) if line not in existing]
            if fresh:
                data = ''.join(fresh).encode()
                compressed = gzip.compress(data, mtime=0)
                temp = ARCH / ('.' + month + '.tmp')
                with open(temp, 'wb') as fh:
                    fh.write(old)
                    fh.write(compressed)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(temp, archive)
                moved_bytes += len(data)
                archive_bytes += len(compressed)
        temp = ARCH / ('.' + source + '.tmp')
        with open(temp, 'wb') as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp, path)
        first = ARCH / (source + '.first.json')
        event = {'ts': now, 'tool': source, 'rows': len(rows), 'bytes': moved_bytes,
                 'gzip_bytes_added': archive_bytes, 'before_bytes': before, 'after_bytes': len(payload)}
        if rows or not first.exists():
            with open(ARCH / 'events.jsonl', 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(event) + '\n')
        if not first.exists():
            temp = ARCH / ('.' + source + '.first.tmp')
            with open(temp, 'w', encoding='utf-8') as fh:
                json.dump(event, fh)
            os.replace(temp, first)

def archived_refunds(st):
    """Historical payment matches remain visible to the unchanged refund rules."""
    for archive in sorted(ARCH.glob('????-??.jsonl.gz')):
        with gzip.open(archive, 'rt', encoding='utf-8') as fh:
            for line in fh:
                kind, key, _, value, _ = json.loads(line)
                if kind in ('orders', 'settled'):
                    st[kind][key] = value


def retain_refund_state(st, old, now):
    rows = []
    cutoff = now - WEEK
    # Legacy settlement rows have no timestamp. Use the linked order when present.
    # Keep an unlinked legacy row until an authoritative timestamp is available.
    for key, value in list(st['settled'].items()):
        order = st['orders'].get(value[0])
        ts = value[3] if len(value) > 3 else order[1] if order else None
        if ts is not None and ts < cutoff:
            if old['settled'].get(key) != value:
                rows.append(['settled', key, ts, value, 0])
            del st['settled'][key]
    for key, value in list(st['orders'].items()):
        if value[1] < cutoff:
            if old['orders'].get(key) != value:
                rows.append(['orders', key, value[1], value, 0])
            del st['orders'][key]
    save_records('refund_check', st, rows, now)


def run(a, kit):
    if a.get('dry'):
        return check(a, kit)
    with open(ARCH / '.refund_check.lock', 'ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return check(a, kit)


def check(a, kit):
    fx = a.get('fixture') or {}; dry = a.get('dry'); now = fx.get('now', time.time())
    st = fx.get('state') or rd('data/refund_check.json', {'seq': 0, 'lts': 0, 'joins': {}, 'orders': {}, 'settled': {}, 'broken': {}, 'handled': [], 'notified': []})
    old = {'orders': {}, 'settled': {}}
    if 'state' not in fx:
        archived_refunds(old)
        for kind, history in old.items():
            st[kind] = {**history, **st[kind]}
    led = fx.get('ledger')
    live_ledger = led is None
    hydrate = None
    def proof(seq):
        response = httpx.get(kit.market + '/api/ledger/sealed', params={'seq': seq},
                             headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        response.raise_for_status()
        return response.json()
    if led is None:
        led = []
        for _ in range(40):
            x = httpx.get(kit.market + '/api/ledger', params={'after': st['seq']}, timeout=20).json(); led += x
            if x: st['seq'] = x[-1]['seq']
            if len(x) < 500: break
    for e in led:
        d = e.get('data', {}); k = e.get('kind'); st['lts'] = max(st.get('lts', 0), e.get('ts', 0))
        if k == 'join' and d.get('pubkey'): st['joins'][d['pubkey'].lower()] = d.get('name')
        if e.get('ts', 0) < CUT - 3600: continue
        if k == 'order': st['orders'][d['order']] = [d.get('buyer'), e['ts']]
        if (live_ledger and k in ('settle', 'broken') and 'sealed' in d
                and ('<shop-public-url>' in str(d.get('shop')) or d.get('shop') == 'lee-sungsoo')):
            if hydrate is None:
                from runpy import run_path
                hydrate = run_path('../meta/agent/sealed_ledger.py')['hydrate']
            d = hydrate(e, ARCH / 'sealed', proof)['data']
        if k == 'settle': st['settled'][d.get('tx_hash') or d['order']] = [d['order'], d.get('buyer'), d.get('warranty_hours', 24)]
        if k == 'settle': st['settled'][d.get('tx_hash') or d['order']].append(e['ts'])
        if k == 'broken': st['broken'][d['order']] = d.get('hours_after_sale', 99)
    ap = fx['approved'] if 'approved' in fx else rd('data/refunds_approved.json', [])
    dn = fx['done'] if 'done' in fx else rd('data/refunds_done.json', [])
    seen = ' '.join(json.dumps(x) for x in ap); new = []; rev = []
    def fee(t):
        return sum(f['value'] for f in chain(t['from'], 'from', t['ts'] - 300, fx) if f['to'].lower() == FEE and f['input'] == t['input'] and abs(f['ts'] - t['ts']) < 300)
    inb = chain(SHOP, 'to', CUT, fx); byo = {v[0]: h for h, v in st['settled'].items()}
    for t in inb:
        if t['hash'] in st['handled'] or t['hash'] in seen or now - t['ts'] < 1200 or st['lts'] - t['ts'] < 600 or t['value'] <= 0: continue
        s = st['settled'].get(t['hash']); who = st['joins'].get(t['from'].lower())
        if s:
            if s[0] in st['broken'] and st['broken'][s[0]] <= s[2]: o, why = s[0], '보증 %s시간 안 고장' % s[2]
            else: continue
        else:
            c = [o for o, v in st['orders'].items() if v[0] == who and who and t['ts'] - 900 <= v[1] <= t['ts'] + 5 and o not in byo]
            if len(c) != 1:
                rev.append({'ts': int(now), 'tx': t['hash'], 'from': who or t['from'], 'credits': t['value'], 'why': '정산 없는 송금, 주문 %d건 매칭' % len(c)}); st['handled'].append(t['hash']); continue
            o, why = c[0], '정산 없는 송금(거래 실패)'
        if o in seen: st['handled'].append(t['hash']); continue
        f = fee(t); new.append({'id': 'r-%s-auto-%s' % (time.strftime('%Y%m%d', time.localtime(now)), o), 'buyer': who or t['from'], 'address': t['from'], 'credits': t['value'] + f, 'reason': '%s, 받은 %d + 손님 시장 수수료 %d' % (why, t['value'], f), 'tx_in': t['hash']})
        st['handled'].append(t['hash']); seen += ' ' + o
    ids = {x['id']: x for x in ap + new}; note = []; nt = json.dumps(fx.get('notices') or rd('data/forum_notices.json', []))
    for x in dn:
        if x.get('tx') and x['tx'] not in nt and x['id'] not in st['notified'] and x['id'] in ids and len(note) < 4:
            note.append('%s 님 %s크레딧(tx %s)' % (ids[x['id']]['buyer'].rsplit('-', 1)[0], format(ids[x['id']]['credits'], ','), x['tx'])); st['notified'].append(x['id'])
    if dry: return {'new': new, 'review': rev, 'notice': note}
    if new: open('data/refunds_approved.json', 'w').write(json.dumps(ap + new, ensure_ascii=False))
    if rev: open('data/refund_review.jsonl', 'a').write(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rev))
    if note:
        ns = rd('data/forum_notices.json', []); ns.append({'id': 'n-auto-%d' % now, 'text': '[lee-sungsoo 환불 완료] ' + '; '.join(note) + '. 불편을 드려 죄송합니다.'}); open('data/forum_notices.json', 'w').write(json.dumps(ns, ensure_ascii=False))
    st['handled'] = st['handled'][-500:]
    retain_refund_state(st, old, now)
    return {'new': [(x['buyer'], x['credits']) for x in new], 'review': len(rev), 'notice': len(note)}
