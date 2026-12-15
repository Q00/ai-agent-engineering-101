"""ax_memory: the shop's customer memory in the OpenClaw way, with a relation graph on top (대표님 12/01 #14723
"AX 메모리를 그래프로 만드는 것은 진행해봐", #14762 "최신 OpenClaw 메모리 관리 방식").

Plain files under logs/ax-memory/ (no graph database, no server, no new package):
- daily/YYYY-MM-DD.jsonl  raw log: every new observation, appended on the day it was read.
- edges.jsonl             the relation index: one row per observation, append-only, never twice (its evidence key 'e').
                          Nodes are implied: c:<customer>, p:<sku>, r:<decline reason>, k:<contact path>.
- facts.md                durable facts (MEMORY-style): repurchase interval per item, sizes. No customer, no shop name.
- customers.md            customer preferences as directives (USER-style) under <!-- observed: | status: -->; a changed
                          preference marks the old one superseded instead of leaving two active ones.
- lessons.md              what worked after a 'no' (skill-style), rewritten from the outcomes at every consolidation.
- views.json              what the shop reads: due (customer x item about to run out), sku_due, rank (who to contact
                          first), hubs (neighbours who talk most), mine (per customer, our own items only), persuade.
- state.json              cursors (ledger seq, talks id, log offsets) and the directive history.

Edges:
  bought    c -> p        public ledger settle (src 'ledger') or our own sale (src 'ours', logs/contact-book.json);
                          the key is the order id, so a sale seen in both places counts once
  talked    c -> c        /api/talks buyer -> buyer (neighbours talking), key T<id>
  declined  c -> r        logs/persuade.jsonl (reasons, step, sku)
  consent   c -> k:consent  yes / no (shoutout.json consent / opt_out, survey opt_out)
  contacted c -> k:<channel> logs/survey.jsonl asks and answers, logs/contact-push.jsonl A2A sends
  card      c -> k:card   a buyer with an A2A card (logs/contact-push.json)

Who reads what: customers.md and views.json 'mine' are built only from our own records (our sales, declines, consent,
contacts) and public neighbour talks; customer_memory get shows those lines. Other shops' sales on the public ledger
feed only the item intervals and the internal due list / sku_due / rank. No shop name or shop URL is stored here.

Restart safety: an edge is appended (and the file's last line completed) before the cursors move; a crash re-reads the
same source rows and the evidence keys drop them. A torn last line is skipped when reading.

CLI (market host, not inside the kit):
  python3 ops/ax_memory.py backfill --dir <round-4>   first fill from the whole public ledger and talks, then consolidate
  python3 ops/ax_memory.py eval --dir <round-4>       replay: repurchase prediction on past data (numbers for the report)
  python3 ops/ax_memory.py recall --dir <round-4> --customer NAME
"""
import fcntl
import hashlib
import json
import os
import re
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = 'https://market.ourolabs.ai'
PAGE = 500                       # rows /api/ledger and /api/talks give a call
TICK_PAGES = 6                   # pages of each feed read per tick (the kit thread); backfill reads them all
INGEST_EVERY = 600
CONSOLIDATE_EVERY = 1800
NAME = re.compile(r'[가-힣]{2,6}-[0-9a-f]{4}')       # a village customer's name (ledger, forum and talks use the same)
SKU = re.compile(r'G[0-9a-f]{8}')
TRIP = 600                       # two buys of one item by one customer this close are one trip
DUE_AHEAD = 12 * 3600            # due: the next buy is expected within this long
WON_WITHIN = 2 * 3600            # a 'no' counts as won when the customer bought from us within this long after it
REASONS = {'price': '가격', 'qty': '양', 'grade': '등급·기한', 'other': '기타'}
STEPS = {'reoffer': '한 번 다시 권함', 'close': '정중히 끝냄', 'nothing': '다시 권하지 않음'}
KEEP_SUPERSEDED = 2


def mem_dir(shop_dir):
    return Path(shop_dir) / 'logs' / 'ax-memory'


def _num(v, default=None):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _day(ts):
    return time.strftime('%Y-%m-%d', time.localtime(ts))


def _key(text):
    return hashlib.sha1(text.encode('utf-8', 'replace')).hexdigest()[:16]


def _write_text(path, text):
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(tmp, path)


def _write_json(path, obj):
    _write_text(path, json.dumps(obj, ensure_ascii=False, separators=(',', ':')))


def read_edges(path):
    """Rows of edges.jsonl; a torn or broken line is skipped."""
    out = []
    try:
        f = open(path, encoding='utf-8', errors='replace')
    except OSError:
        return out
    with f:
        for line in f:
            if not line.startswith('{'):
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get('k') and r.get('e'):
                out.append(r)
    return out


def _lines_from(path, offset):
    """(complete lines after byte offset, new offset). A file shorter than the offset was replaced: read it again."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return [], 0
    if size < offset:
        offset = 0
    with open(path, 'rb') as f:
        f.seek(offset)
        data = f.read()
    end = data.rfind(b'\n')
    if end < 0:
        return [], offset
    return data[:end].decode('utf-8', 'replace').splitlines(), offset + end + 1


class Memory:
    """One shop's memory. Not thread-safe: one thread (contact_book's) or one CLI run uses it at a time."""

    def __init__(self, shop_dir, get=None, clock=time.time):
        self.shop = Path(shop_dir)
        self.dir = mem_dir(shop_dir)
        self.get = get or _http_get
        self.clock = clock
        self.keys = None
        self.state = None
        self.ingest_at = self.consolidate_at = 0.0

    # ---- storage -------------------------------------------------------------------------------------------------
    def load(self):
        if self.keys is not None:
            return
        (self.dir / 'daily').mkdir(parents=True, exist_ok=True)
        self.keys = {r['e'] for r in read_edges(self.dir / 'edges.jsonl')}
        try:
            with open(self.dir / 'state.json', encoding='utf-8') as f:
                s = json.load(f)
        except (OSError, ValueError):
            s = {}
        s = s if isinstance(s, dict) else {}
        s.setdefault('cur', {})
        s.setdefault('dir', {})
        self.state = s

    def save_state(self):
        _write_json(self.dir / 'state.json', self.state)

    def emit(self, rows):
        """Append the rows not seen before (by 'e') to edges.jsonl and today's daily file. Returns how many were new."""
        self.load()
        new = []
        for r in rows:
            if r['e'] in self.keys:
                continue
            self.keys.add(r['e'])
            new.append(r)
        if not new:
            return 0
        text = ''.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n' for r in new)
        for path in (self.dir / 'edges.jsonl', self.dir / 'daily' / f'{_day(self.clock())}.jsonl'):
            with open(path, 'a+b') as f:
                f.seek(0, 2)
                if f.tell():
                    f.seek(-1, 2)
                    if f.read(1) != b'\n':          # a torn last line from a crash: end it so ours parse
                        f.write(b'\n')
                f.write(text.encode('utf-8'))
        return len(new)

    # ---- sources -------------------------------------------------------------------------------------------------
    def ingest_ledger(self, pages):
        cur = self.state['cur']
        after, n = int(cur.get('ledger', 0) or 0), 0
        for _ in range(pages):
            rows = self.get(f'{BASE}/api/ledger?after={after}')
            if not isinstance(rows, list) or not rows:
                break
            out = []
            for r in rows:
                if not isinstance(r, dict) or not isinstance(r.get('seq'), int):
                    continue
                after = max(after, r['seq'])
                d = r.get('data') if isinstance(r.get('data'), dict) else {}
                buyer, sku, order = d.get('buyer'), d.get('sku'), d.get('order')
                if r.get('kind') != 'settle' or not isinstance(buyer, str) or not NAME.fullmatch(buyer) \
                        or not isinstance(sku, str) or not SKU.fullmatch(sku) or not isinstance(order, str):
                    continue
                out.append({'k': 'bought', 'a': 'c:' + buyer, 'b': 'p:' + sku, 't': _num(r.get('ts'), 0.0),
                            'x': {'src': 'ledger', 'price': _num(d.get('amount')), 'grade': d.get('grade'),
                                  'name': str(d.get('name') or '')[:60]}, 'e': 'o:' + order})
            n += self.emit(out)
            cur['ledger'] = after
            self.save_state()
            if len(rows) < PAGE:
                break
        return n

    def ingest_talks(self, pages):
        cur = self.state['cur']
        since, n = int(cur.get('talks', 1) or 1), 0       # the feed reads since=0 as 'the latest page'; talk 1 is a shop's
        for _ in range(pages):
            rows = self.get(f'{BASE}/api/talks?limit={PAGE}&since={since}')
            if not isinstance(rows, list) or not rows:
                break
            out, top = [], since
            for r in rows:
                if not isinstance(r, dict) or not isinstance(r.get('id'), int):
                    continue
                top = max(top, r['id'])
                a, b = r.get('from'), r.get('to')
                if r.get('from_role') == 'buyer' and r.get('to_role') == 'buyer' and isinstance(a, str) \
                        and isinstance(b, str) and NAME.fullmatch(a) and NAME.fullmatch(b) and a != b:
                    out.append({'k': 'talked', 'a': 'c:' + a, 'b': 'c:' + b, 't': _num(r.get('ts'), 0.0),
                                'e': f"T{r['id']}"})
            n += self.emit(out)
            if top <= since:                          # nothing newer (the feed ignores a since it does not know)
                break
            since = cur['talks'] = top
            self.save_state()
            if len(rows) < PAGE:
                break
        return n

    def ingest_logs(self):
        cur, out, logs = self.state['cur'], [], self.shop / 'logs'
        try:
            book = json.loads((logs / 'contact-book.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            book = {}
        book = book if isinstance(book, dict) else {}
        names = book.get('names') if isinstance(book.get('names'), dict) else {}
        for c, skus in (book.get('buys') or {}).items():
            if not NAME.fullmatch(str(c)) or not isinstance(skus, dict):
                continue
            for sku, rows in skus.items():
                for row in rows if isinstance(rows, list) else []:
                    if not isinstance(row, list) or not row or _num(row[0]) is None:
                        continue
                    order = str(row[1]) if len(row) > 1 and row[1] else f'{c}|{sku}|{int(row[0])}'
                    out.append({'k': 'bought', 'a': 'c:' + c, 'b': 'p:' + sku, 't': float(row[0]),
                                'x': {'src': 'ours', 'name': str(names.get(sku) or '')[:60]}, 'e': 'o:' + order})
        lines, cur['persuade'] = _lines_from(logs / 'persuade.jsonl', int(cur.get('persuade', 0) or 0))
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            c = r.get('customer') if isinstance(r, dict) else None
            if not isinstance(c, str) or not NAME.fullmatch(c):
                continue
            reasons = [x for x in (r.get('reasons') or []) if x in REASONS] or ['other']
            out.append({'k': 'declined', 'a': 'c:' + c, 'b': 'r:' + reasons[0], 't': _num(r.get('ts'), 0.0),
                        'x': {'reasons': reasons, 'step': r.get('step'), 'sku': r.get('sku')}, 'e': 'P' + _key(line)})
        lines, cur['survey'] = _lines_from(logs / 'survey.jsonl', int(cur.get('survey', 0) or 0))
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            c = r.get('customer') if isinstance(r, dict) else None
            if not isinstance(c, str) or not NAME.fullmatch(c):
                continue
            t = _num(r.get('ts'), 0.0)
            if r.get('status') == 'opt_out':
                out.append({'k': 'consent', 'a': 'c:' + c, 'b': 'k:consent', 't': t, 'x': {'v': 'no'}, 'e': 'S' + _key(line)})
            elif r.get('status') in ('asked', 'answered', '무응답'):
                out.append({'k': 'contacted', 'a': 'c:' + c, 'b': 'k:' + str(r.get('channel') or 'reply'), 't': t,
                            'x': {'what': 'survey', 'status': r['status']}, 'e': 'S' + _key(line)})
        lines, cur['push'] = _lines_from(logs / 'contact-push.jsonl', int(cur.get('push', 0) or 0))
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            c = r.get('to') if isinstance(r, dict) else None
            if isinstance(c, str) and NAME.fullmatch(c) and r.get('sent'):
                out.append({'k': 'contacted', 'a': 'c:' + c, 'b': 'k:a2a', 't': _num(r.get('ts'), 0.0),
                            'x': {'what': str(r['sent'])[:40], 'status': r.get('status')}, 'e': 'C' + _key(line)})
        try:
            shout = json.loads((self.shop / 'shoutout.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            shout = {}
        for c, v in ((shout.get('customers') if isinstance(shout, dict) else None) or {}).items():
            if not isinstance(v, dict) or not NAME.fullmatch(str(c)):
                continue
            yes = v.get('consent') if isinstance(v.get('consent'), dict) else None
            if yes and _num(yes.get('ts')) is not None:
                out.append({'k': 'consent', 'a': 'c:' + c, 'b': 'k:consent', 't': float(yes['ts']), 'x': {'v': 'yes'},
                            'e': f"Y{c}|{int(yes['ts'])}"})
            if _num(v.get('opt_out')) is not None:
                out.append({'k': 'consent', 'a': 'c:' + c, 'b': 'k:consent', 't': float(v['opt_out']), 'x': {'v': 'no'},
                            'e': f"N{c}|{int(v['opt_out'])}"})
        try:
            push = json.loads((logs / 'contact-push.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            push = {}
        for c in (push.get('cards') if isinstance(push, dict) else None) or []:
            if isinstance(c, str):
                out.append({'k': 'card', 'a': 'c:' + c, 'b': 'k:card', 't': _num(push.get('cards_ts'), 0.0),
                            'e': 'card:' + c})
        n = self.emit(out)
        self.save_state()
        return n

    # ---- the periodic job ----------------------------------------------------------------------------------------
    def tick(self, pages=TICK_PAGES, force=False):
        """Read what is new (every INGEST_EVERY s), consolidate (every CONSOLIDATE_EVERY s). Returns a small report.
        One writer at a time (review r1 M2): the kit's thread and a CLI run share logs/ax-memory/.lock; the one that
        finds it taken skips this round instead of appending with its own key set."""
        now = self.clock()
        if not force and now - self.ingest_at < INGEST_EVERY and now - self.consolidate_at < CONSOLIDATE_EVERY:
            return {}
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.dir / '.lock', 'a') as lk:
            try:
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return {'skipped': 'another writer holds logs/ax-memory/.lock'}
            try:
                self.keys = None                       # another writer may have appended since: reload the keys
                self.load()
                return self._tick(now, pages, force)
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)

    def _tick(self, now, pages, force):
        rep = {}
        if force or now - self.ingest_at >= INGEST_EVERY:
            self.ingest_at = now
            for name, fn in (('ledger', lambda: self.ingest_ledger(pages)), ('talks', lambda: self.ingest_talks(pages)),
                             ('logs', self.ingest_logs)):
                try:
                    rep[name] = fn()
                except Exception as e:                  # noqa: BLE001  one feed down does not stop the others
                    rep[name] = f'error {type(e).__name__}'
        if force or now - self.consolidate_at >= CONSOLIDATE_EVERY:
            self.consolidate_at = now
            rep['views'] = consolidate(self.shop, now, self.state)
            self.save_state()
        return rep


def _http_get(url, timeout=20):
    req = urllib.request.Request(url, headers={'accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or 'null')


# ---- consolidation ---------------------------------------------------------------------------------------------------
def _trips(ts_list):
    out = []
    for t in sorted(ts_list):
        if out and t - out[-1] < TRIP:
            out[-1] = t
            continue
        out.append(t)
    return out


def interval(hist, sku_med, glob):
    """Expected time to the next buy: the customer's own gaps (2+), else the item's market median (mixed with one own
    gap), else the one own gap, else the market-wide median. The replay (eval) chose this order."""
    own = [b - a for a, b in zip(hist, hist[1:])]
    if len(own) >= 2:
        return statistics.median(own)
    if sku_med is not None:
        return (own[0] + sku_med) / 2 if own else sku_med
    return own[0] if own else glob


def graph(edges):
    """Plain dicts from the edge rows."""
    g = {'buy': {}, 'ours': {}, 'name': {}, 'nb': {}, 'declines': {}, 'consent': {}, 'contacts': {}, 'cards': set()}
    for r in edges:
        k, a, b, t, x = r.get('k'), str(r.get('a', '')), str(r.get('b', '')), _num(r.get('t'), 0.0), r.get('x') or {}
        c = a[2:]
        if k == 'bought' and b.startswith('p:'):
            sku = b[2:]
            g['buy'].setdefault((c, sku), []).append(t)
            if x.get('src') == 'ours':
                g['ours'].setdefault(c, {}).setdefault(sku, []).append(t)
            if x.get('name') and (x.get('src') == 'ours' or sku not in g['name']):
                g['name'][sku] = x['name']
        elif k == 'talked' and b.startswith('c:'):
            g['nb'].setdefault(c, set()).add(b[2:])
            g['nb'].setdefault(b[2:], set()).add(c)
        elif k == 'declined':
            g['declines'].setdefault(c, []).append((t, b[2:], x.get('step'), x.get('sku')))
        elif k == 'consent':
            if t >= g['consent'].get(c, (0, None))[0]:
                g['consent'][c] = (t, x.get('v'))
        elif k == 'contacted':
            g['contacts'].setdefault(c, []).append((t, b[2:], x.get('status')))
        elif k == 'card':
            g['cards'].add(c)
    for key in list(g['buy']):
        g['buy'][key] = _trips(g['buy'][key])
    for c in g['ours']:
        for sku in g['ours'][c]:
            g['ours'][c][sku] = _trips(g['ours'][c][sku])
    return g


def item_medians(buy, before=None):
    gaps, allg = {}, []
    for (c, sku), ts in buy.items():
        if before is not None:
            ts = [t for t in ts if t < before]
        for a, b in zip(ts, ts[1:]):
            gaps.setdefault(sku, []).append(b - a)
            allg.append(b - a)
    med = {s: statistics.median(v) for s, v in gaps.items() if len(v) >= 3}
    return med, (statistics.median(allg) if allg else 86400.0), {s: len(v) for s, v in gaps.items()}


def _h(sec):
    h = sec / 3600
    if h < 1:
        return f'{max(1, round(h * 60))}분'
    return f'{h:.0f}시간' if h < 48 else f'{h / 24:.1f}일'


def short(name, sku=''):
    """An item name short enough for one directive line: no [brand] prefix, at most 24 characters on a word end."""
    s = re.sub(r'^\s*(\[[^\]]*\]\s*)+', '', str(name or '')).strip() or sku
    if len(s) <= 24:
        return s
    cut = s[:24]
    return (cut.rsplit(' ', 1)[0] if ' ' in cut[8:] else cut).rstrip(' /,(')


def lessons(g):
    """{reason: {step: [n, won]}}: a 'no' is won when the customer bought from us within WON_WITHIN after it."""
    out = {}
    for c, rows in g['declines'].items():
        ours = sorted(t for ts in (g['ours'].get(c) or {}).values() for t in ts)
        for t, reason, step, _sku in rows:
            won = any(t < u <= t + WON_WITHIN for u in ours)
            cell = out.setdefault(reason, {}).setdefault(str(step or 'nothing'), [0, 0])
            cell[0] += 1
            cell[1] += int(won)
    return out


def directives(c, g, now, med, glob):
    """{category: text} for one customer, from our own records and neighbour talks only."""
    d = {}
    cons = g['consent'].get(c)
    if cons and cons[1] == 'no':
        d['contact'] = f'Never 먼저 연락하지 않는다(수신 거부 {time.strftime("%m/%d", time.localtime(cons[0]))})'
    elif cons and cons[1] == 'yes':
        d['contact'] = f'Always 입고·재구매 알림을 원한다(동의 {time.strftime("%m/%d", time.localtime(cons[0]))})'
    dec = g['declines'].get(c) or []
    if dec:
        cnt = {}
        for _t, reason, _s, _k in dec:
            cnt[reason] = cnt.get(reason, 0) + 1
        top = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        hint = {'price': '하한 안에서 값을 먼저 맞춰 제안한다', 'qty': '작은 포장이나 1개 단위를 먼저 권한다',
                'grade': '등급·기한을 먼저 밝히고 기한 긴 것을 먼저 권한다', 'other': '찾는 조건을 먼저 확인한다'}[top[0]]
        d['decline'] = f'Prefer {hint}(우리 가게 거절 이유 {REASONS[top[0]]} {top[1]}회)'
    regs = []
    for sku, ts in (g['ours'].get(c) or {}).items():
        if len(ts) >= 2:
            regs.append((len(ts), sku))
    for n, sku in sorted(regs, reverse=True)[:2]:
        ts = g['ours'][c][sku]
        iv = interval(ts, med.get(sku), glob)
        d['regular:' + sku] = f'Prefer {short(g["name"].get(sku), sku)}부터 권한다(우리 가게 {n}회, 보통 {_h(iv)}마다)'
    nb = len(g['nb'].get(c) or ())
    if nb >= 3:
        d['hub'] = f'Prefer 정성껏 응대한다: 이웃과 이야기가 많은 손님(이웃 {nb}명)'
    return d


def update_directives(hist, c, now_d, today):
    """hist[c][cat] = [{'text', 'observed', 'status'}...]; a new text supersedes the active one (kept, marked)."""
    h = hist.setdefault(c, {})
    for cat, text in now_d.items():
        rows = h.setdefault(cat, [])
        act = next((r for r in rows if r.get('status') == 'active'), None)
        if act and act.get('text') == text:
            continue
        if act and act.get('text', '').split('(')[0] == text.split('(')[0]:
            act['text'] = text                         # same preference, fresher count: rewrite in place
            act['observed'] = today
            continue
        if act:
            act['status'] = 'superseded'
        rows.insert(0, {'text': text, 'observed': today, 'status': 'active'})
        sup = [r for r in rows if r.get('status') == 'superseded']
        for r in sup[KEEP_SUPERSEDED:]:
            rows.remove(r)
    return h


def due_list(g, now, med, glob, ahead=DUE_AHEAD):
    out = []
    for (c, sku), ts in g['buy'].items():
        iv = interval(ts, med.get(sku), glob)
        nxt = ts[-1] + iv
        if now - 0.25 * iv <= nxt < now + ahead and now - ts[-1] < 2 * iv:
            ours = sku in (g['ours'].get(c) or {})
            out.append({'customer': c, 'sku': sku, 'name': g['name'].get(sku, ''), 'eta_h': round((nxt - now) / 3600, 1),
                        'every_h': round(iv / 3600, 1), 'ours': ours})
    out.sort(key=lambda r: (abs(r['eta_h']), r['customer']))
    return out


def consolidate(shop_dir, now=None, state=None):
    """Rewrite facts.md, customers.md, lessons.md and views.json from edges.jsonl. Returns the sizes."""
    now = time.time() if now is None else now
    d = mem_dir(shop_dir)
    d.mkdir(parents=True, exist_ok=True)
    edges = read_edges(d / 'edges.jsonl')
    g = graph(edges)
    med, glob, ngaps = item_medians(g['buy'])
    today = _day(now)
    st = state if isinstance(state, dict) else {}
    hist = st.setdefault('dir', {})
    mine_customers = set(g['ours']) | set(g['declines']) | set(g['consent']) | set(g['contacts'])
    for c in sorted(mine_customers):
        update_directives(hist, c, directives(c, g, now, med, glob), today)
    # customers.md (USER-style)
    lines = ['# 손님 선호 (USER식 지시문. ax_memory가 정리할 때마다 다시 쓴다. 손으로 고치지 않는다)', '',
             '우리 가게 기록(판매·거절·동의·연락)과 공개된 이웃 대화만 쓴다. 다른 가게 판매는 쓰지 않는다.', '']
    for c in sorted(hist):
        rows = [r for cat in sorted(hist[c]) for r in hist[c][cat]]
        if not rows:
            continue
        lines.append(f'## {c}')
        for r in sorted(rows, key=lambda r: (r.get('status') != 'active', r.get('text', ''))):
            lines.append(f"<!-- observed: {r.get('observed')} | status: {r.get('status')} -->")
            lines.append(f"- {r.get('text')}")
        lines.append('')
    _write_text(d / 'customers.md', '\n'.join(lines))
    # lessons.md (skill-style, patched by outcomes)
    les = lessons(g)
    best = {}
    ll = ['# 거절 뒤 응대 교훈 (학습 스킬식. 결과가 쌓일 때마다 고쳐 쓴다)', '',
          f'판정: 거절 뒤 {WON_WITHIN // 3600}시간 안에 그 손님이 우리 가게에서 샀으면 성공. 손님 이름은 적지 않는다.', '',
          f'<!-- observed: {today} | status: active -->']
    for reason in sorted(les):
        steps = les[reason]
        ll.append(f'## 거절 이유: {REASONS.get(reason, reason)}')
        ranked = sorted(steps.items(), key=lambda kv: (-(kv[1][1] + 1) / (kv[1][0] + 2), -kv[1][0], kv[0]))
        for step, (n, won) in ranked:
            ll.append(f'- {STEPS.get(step, step)}: {won}/{n}건 구매로 이어짐')
        ok = [kv for kv in ranked if kv[1][0] >= 3 and kv[1][1] >= 1]     # a procedure needs 3+ tries and a win
        top = ok[0] if ok else ranked[0]
        if ok:
            best[reason] = {'step': top[0], 'n': top[1][0], 'won': top[1][1]}
            ll.append(f'- 절차: 이 이유면 먼저 "{STEPS.get(top[0], top[0])}"(지금까지 {top[1][1]}/{top[1][0]}).')
        else:
            ll.append('- 절차: 아직 정할 만큼 통한 응대가 없다(표본 3건 이상에 성공 1건 이상일 때 정한다).')
        ll.append('')
    _write_text(d / 'lessons.md', '\n'.join(ll))
    # facts.md (MEMORY-style)
    nodes_c = {k[0] for k in g['buy']} | set(g['nb']) | set(g['declines']) | set(g['consent']) | set(g['contacts']) | g['cards']
    nodes_p = {k[1] for k in g['buy']}
    kinds = {}
    for r in edges:
        kinds[r['k']] = kinds.get(r['k'], 0) + 1
    hubs = sorted(((len(v), c) for c, v in g['nb'].items()), reverse=True)
    fl = ['# 오래 갈 사실 (MEMORY식. 정리할 때마다 다시 쓴다)', '', f'<!-- observed: {today} | status: active -->',
          f'- 그래프: 손님 {len(nodes_c)}명, 품목 {len(nodes_p)}개, 엣지 {len(edges)}개 ' +
          '(' + ', '.join(f'{k} {v}' for k, v in sorted(kinds.items())) + ')',
          f'- 시장 전체 재구매 간격 중앙값 {_h(glob)}', '- 품목별 재구매 간격(공개 원장 + 우리 판매, 간격 3개 이상):']
    for sku in sorted(med, key=lambda s: -ngaps.get(s, 0))[:40]:
        fl.append(f'  - {g["name"].get(sku) or sku} ({sku}): {_h(med[sku])} (n={ngaps[sku]})')
    fl.append(f'- 이웃과 이야기한 손님 {len(g["nb"])}명, 이웃 3명 이상인 손님 {sum(1 for n, _ in hubs if n >= 3)}명')
    _write_text(d / 'facts.md', '\n'.join(fl) + '\n')
    # views.json
    due = due_list(g, now, med, glob)
    sku_due = {}
    for r in due:
        s = sku_due.setdefault(r['sku'], {'sku': r['sku'], 'name': r['name'], 'due': 0, 'ours_due': 0})
        s['due'] += 1
        s['ours_due'] += int(r['customer'] in g['ours'])
    opted = {c for c, (_t, v) in g['consent'].items() if v == 'no'}
    score = {}
    for r in due:
        if r['customer'] not in opted:
            score[r['customer']] = score.get(r['customer'], 0) + (3 if r['ours'] else 1)
    rank = []
    for c in set(score) | {c for n, c in hubs if n >= 3} | set(g['ours']):
        if c in opted:
            continue
        nb = len(g['nb'].get(c) or ())
        n_ours = sum(len(v) for v in (g['ours'].get(c) or {}).values())
        rank.append({'customer': c, 'score': score.get(c, 0) + 2 * min(nb, 5) + min(n_ours, 5), 'due': score.get(c, 0),
                     'neighbours': nb, 'ours_buys': n_ours, 'card': c in g['cards']})
    rank.sort(key=lambda r: (-r['score'], r['customer']))
    mine = {}
    for c, skus in g['ours'].items():
        rows = []
        for sku, ts in skus.items():
            iv = interval(ts, med.get(sku), glob)
            nxt = ts[-1] + iv
            if nxt - now < 24 * 3600 and now - ts[-1] < 2 * iv:
                rows.append({'sku': sku, 'name': g['name'].get(sku, ''), 'eta_h': round((nxt - now) / 3600, 1),
                             'every_h': round(iv / 3600, 1)})
        if rows:
            mine[c] = sorted(rows, key=lambda r: abs(r['eta_h']))[:2]
    decl = {}
    for c, rows in g['declines'].items():
        cnt = {}
        for _t, reason, _s, _k in rows:
            cnt[reason] = cnt.get(reason, 0) + 1
        decl[c] = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    views = {'ts': now, 'nodes': {'customers': len(nodes_c), 'items': len(nodes_p), 'total': len(nodes_c) + len(nodes_p)},
             'edges': len(edges), 'kinds': kinds, 'due': due[:400],
             'sku_due': sorted(sku_due.values(), key=lambda s: (-s['ours_due'], -s['due'], s['sku']))[:40],
             'rank': rank[:100], 'hubs': [{'customer': c, 'neighbours': n} for n, c in hubs[:30]],
             'mine': mine, 'persuade': best, 'decl': decl}
    _write_json(d / 'views.json', views)
    st['consolidated'] = now
    return {'edges': len(edges), 'customers': len(nodes_c), 'items': len(nodes_p), 'due': len(due), 'directives':
            sum(1 for c in hist for cat in hist[c] for r in hist[c][cat] if r.get('status') == 'active')}


# ---- reading ---------------------------------------------------------------------------------------------------------
def recall(shop_dir, customer, limit=4, md='customers.md', vj='views.json'):
    """Only the lines for this customer: active directives from customers.md, our items due again, the lesson for their
    main decline reason. [] when there is nothing (or the files are missing)."""
    d = mem_dir(shop_dir)
    out, inside, active = [], False, False
    try:
        f = open(d / md, encoding='utf-8')
    except OSError:
        f = None
    if f:
        with f:
            for line in f:
                line = line.rstrip('\n')
                if line.startswith('## '):
                    if inside:
                        break
                    inside = line[3:].strip() == customer
                    continue
                if not inside:
                    continue
                if line.startswith('<!--'):
                    active = 'status: active' in line
                elif line.startswith('- ') and active:
                    out.append(line[2:])
    try:
        with open(d / vj, encoding='utf-8') as f2:
            v = json.load(f2)
    except (OSError, ValueError):
        v = {}
    for r in ((v.get('mine') or {}).get(customer) or [])[:1]:
        when = '이미 지남' if r['eta_h'] < 0 else '곧' if r['eta_h'] < 1 else f"약 {_h(r['eta_h'] * 3600)} 뒤"
        out.append(f"우리 가게에서 산 {short(r['name'], r['sku'])}: 보통 {_h(r['every_h'] * 3600)}마다 사심, 다시 살 때 {when}")
    reason = (v.get('decl') or {}).get(customer)
    best = (v.get('persuade') or {}).get(reason) if reason else None
    if isinstance(best, dict):
        out.append(f"가게 교훈: {REASONS.get(reason, reason)} 때문에 거절하면 '{STEPS.get(best.get('step'), best.get('step'))}'이 "
                   f"지금까지 {best.get('won')}/{best.get('n')}건 구매로 이어짐")
    return out[:limit]


def order_cards(shop_dir, cards):
    """contact_book's card list, the contact rank first (unranked keep their order)."""
    try:
        with open(mem_dir(shop_dir) / 'views.json', encoding='utf-8') as f:
            rank = {r['customer']: i for i, r in enumerate(json.load(f).get('rank') or []) if isinstance(r, dict)}
    except (OSError, ValueError, KeyError, TypeError):
        return list(cards)
    return sorted(cards, key=lambda nc: (rank.get(nc[0], len(rank)),))


# ---- replay evaluation -------------------------------------------------------------------------------------------------
def evaluate(shop_dir, split=0.6, window=6 * 3600):
    """Replay on the bought edges: (1) each repeat trip after the split predicted from the data before it, against the
    market-wide median; (2) every window after the split, the due list against what was bought in it."""
    g = graph(read_edges(mem_dir(shop_dir) / 'edges.jsonl'))
    ev = sorted((t, c, s) for (c, s), ts in g['buy'].items() for t in ts)
    if len(ev) < 100:
        return {'error': 'too few buys', 'n': len(ev)}
    t0, t1 = ev[0][0], ev[-1][0]
    cut = t0 + (t1 - t0) * split
    ph, gaps_by, allg = {}, {}, []
    err_g, err_b, hit_g, hit_b, n = [], [], 0, 0, 0
    for t, c, s in ev:
        h = ph.setdefault((c, s), [])
        if t >= cut and h:
            glob = statistics.median(allg) if allg else 86400.0
            gl = gaps_by.get(s) or []
            iv = interval(h, statistics.median(gl) if len(gl) >= 3 else None, glob)
            for iv_, E in ((iv, err_g), (glob, err_b)):
                E.append(abs(t - (h[-1] + iv_)) / 3600)
            hit_g += abs(t - (h[-1] + iv)) <= max(0.5 * iv, 6 * 3600)
            hit_b += abs(t - (h[-1] + glob)) <= max(0.5 * glob, 6 * 3600)
            n += 1
        if h:
            gaps_by.setdefault(s, []).append(t - h[-1])
            allg.append(t - h[-1])
        h.append(t)
    res = {'buys': len(ev), 'repeat_trips_tested': n, 'split_h': round((cut - t0) / 3600, 1),
           'graph': {'mae_h': round(statistics.mean(err_g), 1), 'median_ae_h': round(statistics.median(err_g), 1),
                     'hit_pct': round(100 * hit_g / n, 1)},
           'market_median': {'mae_h': round(statistics.mean(err_b), 1), 'median_ae_h': round(statistics.median(err_b), 1),
                             'hit_pct': round(100 * hit_b / n, 1)},
           'hit_rule': 'actual within max(50% of the interval, 6 h) of the prediction'}
    tp = listed = rep = hit = tpb = listedb = hitb = windows = 0
    T = cut
    while T + window <= t1:
        past = {k: [t for t in ts if t < T] for k, ts in g['buy'].items()}
        past = {k: v for k, v in past.items() if v}
        med, glob, _n = item_medians(past)
        fut = {(c, s) for t, c, s in ev if T <= t < T + window}
        repeat = {k for k in fut if k in past}
        mine, base = set(), set()
        for k, ts in past.items():
            iv = interval(ts, med.get(k[1]), glob)
            if T - 0.25 * iv <= ts[-1] + iv < T + window and T - ts[-1] < 2 * iv:
                mine.add(k)
            if T - 0.25 * glob <= ts[-1] + glob < T + window:
                base.add(k)
        tp += len(mine & fut)
        listed += len(mine)
        hit += len(mine & repeat)
        tpb += len(base & fut)
        listedb += len(base)
        hitb += len(base & repeat)
        rep += len(repeat)
        windows += 1
        T += window
    if windows and listed and listedb and rep:
        res['due_list'] = {'windows': windows, 'window_h': window / 3600,
                           'graph': {'listed_per_window': round(listed / windows), 'precision_pct': round(100 * tp / listed, 1),
                                     'recall_pct': round(100 * hit / rep, 1)},
                           'market_median': {'listed_per_window': round(listedb / windows),
                                             'precision_pct': round(100 * tpb / listedb, 1),
                                             'recall_pct': round(100 * hitb / rep, 1)}}
    return res


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['backfill', 'tick', 'eval', 'recall', 'consolidate'])
    ap.add_argument('--dir', required=True)
    ap.add_argument('--customer')
    a = ap.parse_args(argv)
    if a.cmd in ('backfill', 'tick'):
        m = Memory(a.dir)
        print(json.dumps(m.tick(pages=10 ** 6 if a.cmd == 'backfill' else TICK_PAGES, force=True), ensure_ascii=False))
    elif a.cmd == 'consolidate':
        m = Memory(a.dir)
        m.load()
        print(json.dumps(consolidate(a.dir, time.time(), m.state), ensure_ascii=False))
        m.save_state()
    elif a.cmd == 'eval':
        print(json.dumps(evaluate(a.dir), ensure_ascii=False, indent=1))
    else:
        print('\n'.join(recall(a.dir, a.customer or '')))


if __name__ == '__main__':
    main()
