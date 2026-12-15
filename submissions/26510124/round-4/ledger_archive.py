"""Keep old market ledger rows in an append-only archive and a short recent window in evidence_raw.json.

The market ledger only grows (about 10,000 rows, 5.5 MB a day). Until 2026-12-01 every refresh rewrote the
whole ledger inside state/shop/evidence_raw.json and every reader parsed all of it; the file reached its
32 MB bound and reconciliation stopped.

Layout after compaction:
  .local/ledger-archive.jsonl   rows 1..count, one JSON row a line, never rewritten except after a fork
  .local/ledger-archive.json    {count, tip_hash, bytes, urls}; rows beyond `count` in the file are ignored
  state/shop/evidence_raw.json  raw.ledger = this shop's own archived rows + the unbroken rows count+1..N

Nothing here decides money. `full()` gives accounting the same complete contiguous list as before, or raises:
the archive must be one hash chain from seq 1 and the window must continue it. The reader still proves the
window's last row against the market before appending.
"""
import json
import os
from pathlib import Path
import threading

from purchase_repair import save

WINDOW = 15000   # rows kept in evidence_raw.json; sale references look back six market hours (about 2,500 rows)
SLACK = 2000     # compact only when the window has grown by this much, not on every refresh

_lock = threading.Lock()
_cache = {}      # root -> {'count', 'tip', 'rows', 'offset'}


def paths(root):
    root = Path(root)
    return root/'.local/ledger-archive.jsonl', root/'.local/ledger-archive.json'


def state(root):
    _, summary = paths(root)
    if not summary.exists(): return {'count': 0, 'tip_hash': None, 'bytes': 0, 'urls': []}
    data = json.loads(summary.read_text())
    if (type(data.get('count')) is not int or data['count'] < 0 or type(data.get('bytes')) is not int
            or not isinstance(data.get('urls'), list) or (data['count'] and not isinstance(data.get('tip_hash'), str))):
        raise ValueError('ledger archive summary unreadable')
    return data


def chained(rows, first, link):
    """Rows are seq first, first+1, ... and each `prev` is the hash before it (link, when given, for the first)."""
    for index, row in enumerate(rows):
        if (not isinstance(row, dict) or row.get('seq') != first+index or not isinstance(row.get('hash'), str)
                or not row['hash'] or (link is not None and row.get('prev') != link)): return False
        link = row['hash']
    return True


def tail_start(rows):
    """Index where the unbroken hash-chained tail of a saved ledger begins."""
    k = len(rows)-1
    while k > 0 and isinstance(rows[k], dict) and isinstance(rows[k-1], dict) and rows[k].get('seq') == \
            (rows[k-1].get('seq') or 0)+1 and rows[k].get('prev') == rows[k-1].get('hash'): k -= 1
    return max(k, 0)


def archived(root):
    """All archived rows, parsed once and extended as the archive grows."""
    root = Path(root); info = state(root); archive, _ = paths(root)
    if not info['count']: return [], info
    with _lock:
        for attempt in (0, 1):
            held = _cache.get(str(root))
            if not held or held['count'] > info['count'] or attempt:
                held = {'count': 0, 'tip': None, 'rows': [], 'offset': 0}
            if held['count'] < info['count']:
                rows = list(held['rows'])
                with archive.open('rb') as stream:
                    stream.seek(held['offset'])
                    while len(rows) < info['count']:
                        line = stream.readline()
                        if not line.endswith(b'\n'): raise ValueError('ledger archive is shorter than its summary')
                        rows.append(json.loads(line))
                    offset = stream.tell()
                if not chained(rows[held['count']:], held['count']+1, held['tip']):
                    if attempt: raise ValueError('ledger archive chain is broken')
                    continue   # The file was rebuilt under a stale cache: read it once more from the start.
                held = {'count': len(rows), 'tip': rows[-1]['hash'], 'rows': rows, 'offset': offset}
                _cache[str(root)] = held
            if held['tip'] == info['tip_hash']: return held['rows'], info
        raise ValueError('ledger archive does not match its summary')


def full(root, saved_rows):
    """The complete contiguous ledger for accounting: archive + window. Raises when they do not join."""
    rows, info = archived(root)
    if not info['count']: return saved_rows
    if not isinstance(saved_rows, list): raise ValueError('ledger window unreadable')
    window = [r for r in saved_rows if isinstance(r, dict) and type(r.get('seq')) is int and r['seq'] > info['count']]
    if not window or not chained(window, info['count']+1, info['tip_hash']):
        raise ValueError('ledger window does not continue the archive')
    return rows+window


def mine(row, names):
    """Generous on purpose: a row is kept beside the window when it mentions this shop at all."""
    text = json.dumps(row, ensure_ascii=False).lower()
    return any(name and name.lower() in text for name in names)


def compact(root):
    """Move rows that left the window into the archive. Call under the execution lock, after a reader commit.

    Returns a short status. Any doubt leaves the files as they are: `full()` then fails closed and the
    reader, finding no usable tail, reads the market again.
    """
    root = Path(root); archive, summary = paths(root); raw_path = root/'state/shop/evidence_raw.json'
    raw = json.loads(raw_path.read_text())
    ledger = raw['raw']['ledger']
    if raw['reconciliation'].get('ledger_complete') is not True or not isinstance(ledger, list) or not ledger:
        return 'skipped_incomplete'
    identity = json.loads((root/'.local/shop-identity.json').read_text())
    info = state(root); start = tail_start(ledger); tail = ledger[start:]; first = tail[0].get('seq')
    if first == 1 and chained(tail, 1, None):
        # A whole ledger: the first run, or the reader re-read everything. Keep the archive only if it is a
        # prefix of what the market serves now; otherwise the market's history replaces it.
        if info['count'] and (len(tail) < info['count'] or tail[info['count']-1]['hash'] != info['tip_hash']):
            info = {'count': 0, 'tip_hash': None, 'bytes': 0, 'urls': []}
            with _lock: _cache.pop(str(root), None)
            if archive.exists(): os.truncate(archive, 0)
            save(summary, info)
        own = []
    elif type(first) is int and first <= info['count']+1 and chained(tail, first, None) and (
            first == info['count']+1 and tail[0].get('prev') == info['tip_hash']
            or first <= info['count'] and tail[info['count']-first]['hash'] == info['tip_hash']):
        own = [r for r in ledger[:start] if isinstance(r, dict) and type(r.get('seq')) is int and r['seq'] < first]
    else:
        return 'window_does_not_continue_archive'
    boundary = max(tail[-1]['seq']-WINDOW, info['count'])
    # Normally wait until SLACK rows have left the window. A whole ledger sitting in the file beside an
    # archive that already covers part of it is trimmed at once.
    if boundary-info['count'] < SLACK and not (first == 1 and info['count']): return 'window_small'
    moving = [r for r in tail if info['count'] < r['seq'] <= boundary]
    urls = set(info['urls'])
    for row in tail:
        d = row.get('data')
        if row.get('kind') == 'join' and isinstance(d, dict) and d.get('name') == identity['shop'] and isinstance(d.get('url'), str):
            urls.add(d['url'].rstrip('/'))
    names = [identity['shop'], identity['wallet'], *sorted(urls)]
    if moving:
        if archive.exists() and archive.stat().st_size > info['bytes']: os.truncate(archive, info['bytes'])
        archive.parent.mkdir(parents=True, exist_ok=True)
        with archive.open('ab') as stream:
            for row in moving: stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode()+b'\n')
            stream.flush(); os.fsync(stream.fileno()); size = stream.tell()
        info = {'count': boundary, 'tip_hash': moving[-1]['hash'], 'bytes': size, 'urls': sorted(urls)}
        save(summary, info)
    # Own rows already archived stay readable beside the window: the reader and the audit tools count them.
    kept = {r['seq']: r for r in own if r['seq'] <= info['count']}
    for row in tail:
        if row['seq'] <= info['count'] and mine(row, names): kept[row['seq']] = row
    raw['raw']['ledger'] = [kept[s] for s in sorted(kept)]+[r for r in tail if r['seq'] > info['count']]
    save(raw_path, raw)
    return 'archived' if moving else 'trimmed'
