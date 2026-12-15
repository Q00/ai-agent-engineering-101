"""Rolling 24h market forum missed-demand & buyer-settle cache (zero-LLM incremental collector).

Single GET /api/forum?limit=100 only spans ~12-15 minutes of market traffic. Using
GET /api/forum?since=<last_id>&limit=100 incrementally accumulates a full 24h rolling
window (~10,000+ posts / ~5,000+ buyer posts) into logs/forum-demand-cache.json while
keeping only compact buyer out-of-stock posts (~100 KB total).

Alongside forum posts, update_settle_cache() incrementally collects exact market-wide
paid settles (buyer, sku, ts) from GET /api/ledger?after=<seq> into logs/ledger-settle-cache.json,
persisting `earliest_seq`, `covered_from_ts`, and `backfill_done` so partial budgets resume
contiguously without gaps and fail closed until full lookback coverage is verified.
load_buyer_purchases() unions those with local logs/contact-book.json and logs/sales.jsonl
(joined with logs/checkouts.jsonl) so compute_forum_unmet_deltas() can subtract authors who
already bought the requested SKU and return only the unmet demand delta.

CLI:
  ~/ax-round4-venv/bin/python -I ops/forum_demand.py --dir . [--bootstrap 35] [--budget 15]
"""
import argparse
import importlib.util
import json
import math
import os
import re
import threading
import time
from pathlib import Path

import httpx

BASE = 'https://market.ourolabs.ai'
CACHE_REL = 'logs/forum-demand-cache.json'
SETTLE_CACHE_REL = 'logs/ledger-settle-cache.json'
SALES_REL = 'logs/sales.jsonl'
CHECKOUTS_REL = 'logs/checkouts.jsonl'
CONTACT_BOOK_REL = 'logs/contact-book.json'
KEEP_H = 26
MAX_CACHED = 2000
MAX_SETTLES = 12000
BATCH_LIMIT = 100
SETTLE_BATCH_LIMIT = 500
HTTP_TIMEOUT = 4.0
SETTLE_PRE_SLACK_S = 900       # 15m before forum post: covers same-visit settle right before review post
FUTURE_SKEW_S = 300            # ignore corrupt timestamps >5m in the future
CACHE_CLOCK_SKEW_S = 60        # allow up to 60s cross-thread cache refresh ahead of caller's `now`
CACHE_MAX_AGE_S = 3600         # 1h freshness gate for unmet-delta computation
JSONL_TAIL_BYTES = 4 * 1024 * 1024

# Pre-filter: store only buyer posts that plausibly mention a missed / out-of-stock item.
# Full strict clause/catalog/profit verification runs in food_candidates.missed_demand.
BUYER_MISS_HINT = re.compile(
    r'재고가|재고\s*없|재고는\s*없|품절|없다고|없다네요|없대서|없대요|없어서|없었|없네요|없습니다|없어요|없는\s*(?:거|점|편)|못\s*(?:구|샀|사)|취급\s*안'
)

_FC_LOGIC_MOD = None


def _finite_ts(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v)


def _nonneg_int(v):
    return v if type(v) is int and v >= 0 else 0


def _fetch_page(client, base, since=None):
    params = {'limit': BATCH_LIMIT}
    if since is not None:
        params['since'] = int(since)
    r = client.get(base.rstrip('/') + '/api/forum', params=params, timeout=HTTP_TIMEOUT)
    if r.status_code != 200:
        return []
    data = r.json()
    rows = data if isinstance(data, list) else (data.get('posts') if isinstance(data, dict) else [])
    return [p for p in (rows or []) if isinstance(p, dict)]


def _fetch_ledger_page(client, base, after=None):
    """Fetch a ledger batch; raise on HTTP errors or malformed non-list payloads so callers fail open cleanly."""
    params = {}
    if after is not None:
        params['after'] = int(after)
    r = client.get(base.rstrip('/') + '/api/ledger', params=params, timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict) and isinstance(data.get('rows'), list):
        rows = data['rows']
    else:
        raise ValueError(f'unexpected ledger payload type: {type(data).__name__}')
    dicts = [row for row in rows if isinstance(row, dict)]
    if rows and not dicts:
        raise ValueError('ledger payload contains no valid dict rows')
    return dicts


def _save_json_atomic(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, str(p))
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_cache(shop_dir):
    p = Path(shop_dir) / CACHE_REL
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        if isinstance(d, dict) and isinstance(d.get('posts'), list):
            return d
    except (OSError, ValueError):
        pass
    return {'as_of': 0, 'last_id': 0, 'seen_total': 0, 'posts': []}


def _save_cache(shop_dir, data):
    _save_json_atomic(Path(shop_dir) / CACHE_REL, data)


def load_settle_cache(shop_dir):
    p = Path(shop_dir) / SETTLE_CACHE_REL
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        if isinstance(d, dict) and isinstance(d.get('settles'), list):
            return d
    except (OSError, ValueError):
        pass
    return {
        'as_of': 0, 'last_seq': 0, 'earliest_seq': 0,
        'covered_from_ts': None, 'backfill_done': False,
        'seen_total': 0, 'settles': [],
    }


def _save_settle_cache(shop_dir, data):
    _save_json_atomic(Path(shop_dir) / SETTLE_CACHE_REL, data)


def _compact_post(p):
    pid = p.get('id')
    ts = _finite_ts(p.get('ts'))
    if type(pid) is not int or ts is None:
        return None
    if p.get('role') != 'buyer':
        return None
    txt = str(p.get('text') or '').strip()
    if not txt or not BUYER_MISS_HINT.search(txt):
        return None
    return {
        'id': pid,
        'ts': int(ts),
        'role': 'buyer',
        'author': str(p.get('author') or '')[:60],
        'text': txt[:360],
    }


def _compact_settle(row):
    seq = row.get('seq')
    ts = _finite_ts(row.get('ts'))
    if type(seq) is not int or seq <= 0 or ts is None:
        return None
    if row.get('kind') != 'settle':
        return None
    d = row.get('data')
    if not isinstance(d, dict):
        return None
    tx_hash = d.get('tx_hash')
    if not isinstance(tx_hash, str) or not tx_hash.strip():
        return None
    raw_buyer = d.get('buyer')
    raw_sku = d.get('sku') if isinstance(d.get('sku'), str) and d['sku'].strip() else d.get('item')
    if not isinstance(raw_buyer, str) or not isinstance(raw_sku, str):
        return None
    buyer = raw_buyer.strip()
    sku = raw_sku.strip()
    if not buyer or not sku:
        return None
    return {
        'seq': seq,
        'ts': int(ts),
        'buyer': buyer[:60],
        'sku': sku[:32],
    }


def update_cache(shop_dir, base=BASE, max_batches=8, bootstrap_batches=30, budget_s=4.0, fetch_fn=None, now=None):
    """Incrementally pull new forum posts since last_id and persist compact 24h buyer miss posts.
    Fail-open: network errors never raise and keep prior cache intact."""
    now = time.time() if now is None else float(now)
    mono0 = time.monotonic()
    deadline = mono0 + max(0.5, float(budget_s))
    cache = load_cache(shop_dir)
    last_id = _nonneg_int(cache.get('last_id'))
    by_id = {}
    cutoff = now - KEEP_H * 3600
    for row in cache.get('posts') or []:
        if isinstance(row, dict) and type(row.get('id')) is int and (row.get('ts') or 0) >= cutoff:
            by_id[row['id']] = row

    fetched_batches = 0
    seen_new = 0
    added = 0
    client = None
    try:
        if fetch_fn is None:
            client = httpx.Client(timeout=HTTP_TIMEOUT)
            get_page = lambda since=None: _fetch_page(client, base, since=since)
        else:
            get_page = fetch_fn

        if last_id <= 0:
            # First run: discover latest id, then walk forward from bootstrap window
            latest = get_page(None)
            fetched_batches += 1
            ids = [p.get('id') for p in latest if type(p.get('id')) is int]
            if not ids:
                return {'ok': False, 'error': 'empty forum', 'cached': len(by_id), 'last_id': last_id}
            max_id = max(ids)
            cur = max(0, max_id - max(1, int(bootstrap_batches)) * BATCH_LIMIT)
            for p in latest:
                c = _compact_post(p)
                if c and c['ts'] >= cutoff:
                    if c['id'] not in by_id:
                        added += 1
                    by_id[c['id']] = c
            seen_new += len(latest)
            last_id = max(last_id, max_id)
            limit_loops = max(1, int(bootstrap_batches))
            while cur < max_id and fetched_batches <= limit_loops and time.monotonic() < deadline:
                batch = get_page(cur)
                fetched_batches += 1
                if not batch:
                    break
                seen_new += len(batch)
                b_ids = [p.get('id') for p in batch if type(p.get('id')) is int]
                if not b_ids:
                    break
                for p in batch:
                    c = _compact_post(p)
                    if c and c['ts'] >= cutoff:
                        if c['id'] not in by_id:
                            added += 1
                        by_id[c['id']] = c
                nxt = max(b_ids)
                if nxt > last_id:
                    last_id = nxt
                if nxt <= cur or len(batch) < BATCH_LIMIT:
                    break
                cur = nxt
        else:
            cur = last_id
            while fetched_batches < max(1, int(max_batches)) and time.monotonic() < deadline:
                batch = get_page(cur)
                fetched_batches += 1
                if not batch:
                    break
                seen_new += len(batch)
                b_ids = [p.get('id') for p in batch if type(p.get('id')) is int]
                if not b_ids:
                    break
                for p in batch:
                    c = _compact_post(p)
                    if c and c['ts'] >= cutoff:
                        if c['id'] not in by_id:
                            added += 1
                        by_id[c['id']] = c
                nxt = max(b_ids)
                if nxt > last_id:
                    last_id = nxt
                if nxt <= cur or len(batch) < BATCH_LIMIT:
                    break
                cur = nxt
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}: {str(e)[:120]}', 'cached': len(by_id), 'last_id': last_id}
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    kept = sorted(by_id.values(), key=lambda x: x['id'])[-MAX_CACHED:]
    out = {
        'as_of': int(now),
        'last_id': last_id,
        'seen_total': _nonneg_int(cache.get('seen_total')) + seen_new,
        'posts': kept,
    }
    try:
        _save_cache(shop_dir, out)
    except OSError as e:
        return {'ok': False, 'error': str(e), 'cached': len(kept), 'last_id': last_id}
    return {
        'ok': True,
        'batches': fetched_batches,
        'seen_new': seen_new,
        'added': added,
        'cached': len(kept),
        'last_id': last_id,
        'elapsed_s': round(time.monotonic() - mono0, 2),
    }


def update_settle_cache(shop_dir, base=BASE, max_batches=10, bootstrap_batches=22, budget_s=3.0, fetch_fn=None, now=None):
    """Incrementally pull paid market-wide settles from /api/ledger into logs/ledger-settle-cache.json.

    Coverage & freshness invariants:
    - Bootstrap walks contiguously backward from `after=-500` and persists `earliest_seq`, `covered_from_ts`,
      and `backfill_done`. If budget or batch caps stop bootstrap early, subsequent ticks resume backward
      backfill until `earliest_seq <= 1` or `covered_from_ts <= cutoff` (26h).
    - `as_of` is stamped to `int(now)` ONLY when the forward walk actually reached the ledger tip; if capped
      behind the tip, `as_of` reflects the max ledger timestamp actually ingested (never masking lag as fresh).
    - `MAX_SETTLES` truncation clamps `covered_from_ts` upward to the oldest retained settle timestamp.
    - Fail-open: HTTP/network/payload/IO errors never raise and preserve prior cache & `as_of` intact.
    """
    now = time.time() if now is None else float(now)
    mono0 = time.monotonic()
    deadline = mono0 + max(0.5, float(budget_s))
    cache = load_settle_cache(shop_dir)
    last_seq = _nonneg_int(cache.get('last_seq'))
    earliest_seq = _nonneg_int(cache.get('earliest_seq'))
    covered_from_ts = _finite_ts(cache.get('covered_from_ts'))
    prior_as_of = _nonneg_int(cache.get('as_of'))
    prior_seen = _nonneg_int(cache.get('seen_total'))
    by_seq = {}
    cutoff = now - KEEP_H * 3600
    max_ts_ok = now + FUTURE_SKEW_S
    for row in cache.get('settles') or []:
        if isinstance(row, dict) and type(row.get('seq')) is int and row['seq'] > 0:
            rts = _finite_ts(row.get('ts'))
            if (rts is not None and cutoff <= rts <= max_ts_ok
                    and isinstance(row.get('buyer'), str) and row['buyer'].strip()
                    and isinstance(row.get('sku'), str) and row['sku'].strip()):
                by_seq[row['seq']] = row

    fetched_batches = 0
    seen_new = 0
    added = 0
    reached_tip = False
    max_ingested_ts = None
    client = None

    def _ingest(rows):
        nonlocal added, max_ingested_ts
        min_ts = None
        for r in rows:
            if not isinstance(r, dict):
                continue
            rts = _finite_ts(r.get('ts'))
            if rts is not None and 0 < rts <= max_ts_ok:
                min_ts = rts if min_ts is None else min(min_ts, rts)
                max_ingested_ts = rts if max_ingested_ts is None else max(max_ingested_ts, rts)
            c = _compact_settle(r)
            if c and cutoff <= c['ts'] <= max_ts_ok:
                if c['seq'] not in by_seq:
                    added += 1
                by_seq[c['seq']] = c
        return min_ts

    def _walk_backward(limit_total_batches):
        nonlocal fetched_batches, seen_new, earliest_seq, covered_from_ts
        while (earliest_seq > 1 and len(by_seq) < MAX_SETTLES
               and fetched_batches < limit_total_batches and time.monotonic() < deadline):
            if covered_from_ts is not None and covered_from_ts <= cutoff:
                break
            after_arg = max(0, earliest_seq - 1 - SETTLE_BATCH_LIMIT)
            batch = get_page(after_arg)
            fetched_batches += 1
            if not batch:
                break
            seen_new += len(batch)
            b_seqs = [r.get('seq') for r in batch if isinstance(r, dict) and type(r.get('seq')) is int and r['seq'] > 0]
            if not b_seqs:
                raise ValueError('ledger backward batch missing valid positive seq')
            b_min_ts = _ingest(batch)
            if b_min_ts is not None:
                covered_from_ts = b_min_ts if covered_from_ts is None else min(covered_from_ts, b_min_ts)
            new_earliest = min(b_seqs)
            if after_arg == 0 and new_earliest <= earliest_seq:
                earliest_seq = 1
                break
            if new_earliest >= earliest_seq:
                break
            earliest_seq = new_earliest

    try:
        if fetch_fn is None:
            client = httpx.Client(timeout=HTTP_TIMEOUT)
            get_page = lambda after=None: _fetch_ledger_page(client, base, after=after)
        else:
            get_page = fetch_fn

        if last_seq <= 0:
            latest = get_page(-SETTLE_BATCH_LIMIT)
            fetched_batches += 1
            seqs = [r.get('seq') for r in latest if isinstance(r, dict) and type(r.get('seq')) is int and r['seq'] > 0]
            if not seqs:
                return {'ok': False, 'error': 'empty ledger', 'cached': len(by_seq), 'last_seq': last_seq}
            seen_new += len(latest)
            min_ts = _ingest(latest)
            max_seq = max(seqs)
            earliest_seq = 1 if len(latest) < SETTLE_BATCH_LIMIT else min(seqs)
            covered_from_ts = min_ts
            last_seq = max(last_seq, max_seq)
            reached_tip = True
            _walk_backward(max(1, int(bootstrap_batches)))
        else:
            if earliest_seq <= 0:
                earliest_seq = min(by_seq) if by_seq else last_seq
            cur = last_seq
            fwd_limit = max(1, int(max_batches))
            while fetched_batches < fwd_limit and time.monotonic() < deadline:
                batch = get_page(cur)
                fetched_batches += 1
                if not batch:
                    reached_tip = True
                    break
                seen_new += len(batch)
                b_seqs = [r.get('seq') for r in batch if isinstance(r, dict) and type(r.get('seq')) is int and r['seq'] > 0]
                if not b_seqs:
                    raise ValueError('ledger batch missing valid positive seq')
                b_min_ts = _ingest(batch)
                if covered_from_ts is None and b_min_ts is not None:
                    covered_from_ts = b_min_ts
                nxt = max(b_seqs)
                if nxt > last_seq:
                    last_seq = nxt
                if len(batch) < SETTLE_BATCH_LIMIT:
                    reached_tip = True
                    break
                if nxt <= cur:
                    break
                cur = nxt
            # Resume incomplete backward backfill if budget & batch room remain
            if earliest_seq > 1 and (covered_from_ts is None or covered_from_ts > cutoff):
                _walk_backward(max(fwd_limit, int(bootstrap_batches)))
    except Exception as e:
        return {'ok': False, 'error': f'{type(e).__name__}: {str(e)[:120]}', 'cached': len(by_seq), 'last_seq': last_seq}
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    all_sorted = sorted(by_seq.values(), key=lambda x: x['seq'])
    truncated = len(all_sorted) > MAX_SETTLES
    kept = all_sorted[-MAX_SETTLES:]
    if truncated and kept:
        earliest_seq = kept[0]['seq']
    if kept and (truncated or (len(kept) >= MAX_SETTLES and earliest_seq > 1)):
        oldest_kept_ts = float(kept[0]['ts'])
        covered_from_ts = oldest_kept_ts if covered_from_ts is None else max(covered_from_ts, oldest_kept_ts)

    backfill_done = bool(
        (not truncated and len(kept) < MAX_SETTLES and earliest_seq == 1)
        or (covered_from_ts is not None and covered_from_ts <= cutoff)
    )
    if reached_tip:
        as_of_val = int(now)
    elif max_ingested_ts is not None:
        as_of_val = int(max(prior_as_of, max_ingested_ts))
    else:
        as_of_val = prior_as_of

    out = {
        'as_of': as_of_val,
        'last_seq': last_seq,
        'earliest_seq': earliest_seq,
        'covered_from_ts': int(covered_from_ts) if covered_from_ts is not None else None,
        'backfill_done': backfill_done,
        'seen_total': prior_seen + seen_new,
        'settles': kept,
    }
    try:
        _save_settle_cache(shop_dir, out)
    except OSError as e:
        return {'ok': False, 'error': str(e), 'cached': len(kept), 'last_seq': last_seq}
    return {
        'ok': True,
        'batches': fetched_batches,
        'seen_new': seen_new,
        'added': added,
        'cached': len(kept),
        'last_seq': last_seq,
        'earliest_seq': earliest_seq,
        'backfill_done': backfill_done,
        'reached_tip': reached_tip,
        'elapsed_s': round(time.monotonic() - mono0, 2),
    }


def _read_jsonl_tail(path, max_bytes=JSONL_TAIL_BYTES):
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            end = f.tell()
            if end > max_bytes:
                f.seek(end - max_bytes)
                f.readline()  # discard partial first line
            else:
                f.seek(0)
            lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def load_buyer_purchases(shop_dir, now=None, lookback_h=24, pre_slack_s=SETTLE_PRE_SLACK_S):
    """Build exact {(buyer_name, sku): sorted [settle_ts, ...]} by unioning:
      1) logs/ledger-settle-cache.json (market-wide /api/ledger settles across all shops)
      2) logs/contact-book.json (our shop's buyer-named purchases)
      3) logs/sales.jsonl joined with logs/checkouts.jsonl (plus checkouts `settled` rows)
    Fail-open on missing/corrupt files; filters out non-finite or >FUTURE_SKEW_S future timestamps."""
    now = time.time() if now is None else float(now)
    cutoff = now - float(lookback_h) * 3600.0 - float(pre_slack_s)
    max_ts = now + FUTURE_SKEW_S
    bag = {}

    def _add(buyer, sku, ts_val):
        if not isinstance(buyer, str) or not isinstance(sku, str):
            return
        b = buyer.strip()
        s = sku.strip()
        ts = _finite_ts(ts_val)
        if not b or not s or ts is None or ts < cutoff or ts > max_ts:
            return
        bag.setdefault((b, s), set()).add(ts)

    # 1) Market-wide ledger settle cache
    sc = load_settle_cache(shop_dir)
    for row in sc.get('settles') or []:
        if isinstance(row, dict):
            _add(row.get('buyer'), row.get('sku'), row.get('ts'))

    # 2) Our shop's contact-book.json
    cb_path = Path(shop_dir) / CONTACT_BOOK_REL
    try:
        cb = json.loads(cb_path.read_text(encoding='utf-8'))
        buys = cb.get('buys') if isinstance(cb, dict) else None
        if isinstance(buys, dict):
            for buyer, sku_map in buys.items():
                if not isinstance(sku_map, dict):
                    continue
                for sku, rows in sku_map.items():
                    if not isinstance(rows, list):
                        continue
                    for entry in rows:
                        if isinstance(entry, (list, tuple)) and entry:
                            _add(buyer, sku, entry[0])
                        elif isinstance(entry, dict):
                            _add(buyer, sku, entry.get('ts'))
    except (OSError, ValueError):
        pass

    # 3) Local logs/checkouts.jsonl (`issued` join map + unsealed `settled` rows) & logs/sales.jsonl
    by_digest = {}
    by_order = {}
    for co in _read_jsonl_tail(Path(shop_dir) / CHECKOUTS_REL):
        ev = co.get('event')
        raw_buyer = co.get('buyer')
        buyer_s = raw_buyer.strip() if isinstance(raw_buyer, str) and raw_buyer.strip() else None
        if ev == 'issued' and buyer_s:
            dig = co.get('digest_hex')
            if isinstance(dig, str) and dig.strip():
                by_digest[dig.strip().lower()] = buyer_s
            ord_id = co.get('order')
            if isinstance(ord_id, str) and ord_id.strip():
                by_order[ord_id.strip()] = buyer_s
        elif ev == 'settled':
            sb = buyer_s
            if not sb:
                dig = co.get('digest_hex') or co.get('checkout_digest_hex')
                if isinstance(dig, str) and dig.strip():
                    sb = by_digest.get(dig.strip().lower())
            if not sb:
                ord_id = co.get('order') or co.get('checkout_order')
                if isinstance(ord_id, str) and ord_id.strip():
                    sb = by_order.get(ord_id.strip())
            if sb:
                _add(sb, co.get('sku'), co.get('ts'))

    for sale in _read_jsonl_tail(Path(shop_dir) / SALES_REL):
        sku = sale.get('sku')
        if not isinstance(sku, str) or not sku.strip():
            continue
        raw_b = sale.get('buyer')
        buyer = raw_b.strip() if isinstance(raw_b, str) and raw_b.strip() else None
        if not buyer:
            cdig = sale.get('checkout_digest_hex')
            if isinstance(cdig, str) and cdig.strip():
                buyer = by_digest.get(cdig.strip().lower())
        if not buyer:
            cord = sale.get('checkout_order')
            if isinstance(cord, str) and cord.strip():
                buyer = by_order.get(cord.strip())
        if buyer:
            _add(buyer, sku, sale.get('ts'))

    return {k: sorted(v) for k, v in bag.items()}


def compute_forum_unmet_deltas(posts, buyer_purchases, sku_matcher, now=None, lookback_h=24, pre_slack_s=SETTLE_PRE_SLACK_S):
    """Compare unique forum demand authors per SKU against each author's confirmed purchases.

    An author's latest forum demand post at `post_ts` is considered already fulfilled (bought) if that exact
    author has any confirmed settle timestamp `sts >= post_ts - pre_slack_s` (covering both same-visit settles
    right before posting and subsequent purchases after posting). Earlier settles before `post_ts - pre_slack_s`
    do NOT cancel a later demand post.

    Returns {sku: {'demand': int, 'bought': int, 'unmet': int}}.
    """
    now = time.time() if now is None else float(now)
    lookback_s = float(lookback_h) * 3600.0
    max_ts = now + FUTURE_SKEW_S
    purchases = buyer_purchases if isinstance(buyer_purchases, dict) else {}

    # sku -> {author: latest_post_ts}
    demand_by_sku = {}
    for p in posts if isinstance(posts, list) else []:
        if not isinstance(p, dict):
            continue
        if p.get('role') not in (None, 'buyer'):
            continue
        author = p.get('author')
        if not isinstance(author, str) or not author.strip():
            continue
        author = author.strip()
        ts = _finite_ts(p.get('ts'))
        if ts is None or ts > max_ts or (now - ts) > lookback_s:
            continue
        text = p.get('text')
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            skus = sku_matcher(text) or ()
        except Exception:
            skus = ()
        for sku in skus:
            if not isinstance(sku, str) or not sku.strip():
                continue
            s = sku.strip()
            amap = demand_by_sku.setdefault(s, {})
            if ts > amap.get(author, float('-inf')):
                amap[author] = ts

    out = {}
    for sku, amap in demand_by_sku.items():
        demand_n = len(amap)
        bought_n = 0
        for author, post_ts in amap.items():
            tss = purchases.get((author, sku))
            if not tss:
                continue
            threshold = post_ts - float(pre_slack_s)
            if any(
                (sts := _finite_ts(x)) is not None and threshold <= sts <= max_ts
                for x in tss
            ):
                bought_n += 1
        out[sku] = {
            'demand': demand_n,
            'bought': bought_n,
            'unmet': max(0, demand_n - bought_n),
        }
    return out


def _load_food_candidates_logic():
    global _FC_LOGIC_MOD
    if _FC_LOGIC_MOD is not None:
        return _FC_LOGIC_MOD
    logic_path = Path(__file__).resolve().parent / 'tools_src' / 'food_candidates' / 'logic.py'
    if not logic_path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location('_ax_food_candidates_logic', str(logic_path))
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _FC_LOGIC_MOD = mod
        return mod
    except Exception:
        return None


def _settle_cache_ready(scache, now, lookback_h, pre_slack_s, cache_max_age_s):
    """Fail-closed freshness + lookback coverage gate for ledger-settle-cache.json."""
    if not isinstance(scache, dict) or not isinstance(scache.get('settles'), list):
        return False
    s_asof = _finite_ts(scache.get('as_of'))
    if s_asof is None or not (-CACHE_CLOCK_SKEW_S <= now - s_asof <= cache_max_age_s):
        return False
    last_seq = scache.get('last_seq')
    if type(last_seq) is not int or last_seq <= 0:
        return False
    if scache.get('backfill_done') is True:
        return True
    cov = _finite_ts(scache.get('covered_from_ts'))
    needed_from = now - float(lookback_h) * 3600.0 - float(pre_slack_s)
    return cov is not None and cov <= needed_from


def compute_shop_forum_deltas(shop_dir, pc_items, now=None, lookback_h=24, pre_slack_s=SETTLE_PRE_SLACK_S,
                              cache_max_age_s=CACHE_MAX_AGE_S):
    """Shop-level helper: fail-closed unless BOTH forum-demand-cache is fresh AND ledger-settle-cache is fresh
    with full lookback coverage (`backfill_done` or `covered_from_ts <= now - lookback - pre_slack`).
    Uses price_ceiling_data food items + food_candidates verified phrase/SKU matcher (food-only, zero traps)."""
    now = time.time() if now is None else float(now)
    if not isinstance(pc_items, dict) or not pc_items:
        return {}
    fcache = load_cache(shop_dir)
    scache = load_settle_cache(shop_dir)
    f_asof = _finite_ts(fcache.get('as_of'))
    if f_asof is None or not (-CACHE_CLOCK_SKEW_S <= now - f_asof <= cache_max_age_s):
        return {}
    if not _settle_cache_ready(scache, now, lookback_h, pre_slack_s, cache_max_age_s):
        return {}
    posts = fcache.get('posts') or []
    if not posts:
        return {}
    fc_mod = _load_food_candidates_logic()
    if fc_mod is None:
        return {}
    cat_items = []
    for sku, row in pc_items.items():
        if isinstance(sku, str) and isinstance(row, list) and len(row) >= 4 and row[1] == 'food':
            cat_items.append({'sku': sku, 'name': row[0], 'kind': row[1], 'shelf_hours': row[3]})
    if not cat_items:
        return {}

    def _match_text(text):
        found = []
        for ph in fc_mod._missed_phrases(text, is_survey=False):
            m = fc_mod._match_missed_sku(ph, cat_items, pc_items, {})
            if m and m.get('sku') and m.get('kind') == 'food':
                found.append(m['sku'])
        return found

    purchases = load_buyer_purchases(shop_dir, now=now, lookback_h=lookback_h, pre_slack_s=pre_slack_s)
    return compute_forum_unmet_deltas(
        posts, purchases, _match_text, now=now, lookback_h=lookback_h, pre_slack_s=pre_slack_s
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='.')
    ap.add_argument('--market', default=BASE)
    ap.add_argument('--bootstrap', type=int, default=35)
    ap.add_argument('--batches', type=int, default=12)
    ap.add_argument('--budget', type=float, default=12.0)
    ap.add_argument('--no-settles', action='store_true')
    a = ap.parse_args()
    res = update_cache(a.dir, base=a.market, max_batches=a.batches, bootstrap_batches=a.bootstrap, budget_s=a.budget)
    if not a.no_settles:
        res['settles'] = update_settle_cache(a.dir, base=a.market, max_batches=a.batches,
                                             bootstrap_batches=max(10, a.bootstrap), budget_s=a.budget)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == '__main__':
    main()
