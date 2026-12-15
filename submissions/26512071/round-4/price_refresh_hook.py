"""Owned lazy refresh on ordinary runtime boundaries (no cron, no model call, no paid polling).

maybe_refresh(root, call_tool) is cheap when nothing is due: one activation read + one stat. When the parent
activation is ACTIVE and the last attempt is older than refresh_seconds (bounds, default 900), ONE background
thread collects the raw public ledger, reads authenticated inventory through the official shop_inventory_read
tool and runs price_snapshot.propose (frozen v4 in its isolated child). Any failure publishes a rejected
proposal (price_snapshot always supersedes), so consumers fail closed; nothing stale is resurrected.
Staging/closed modes never refresh. The unreviewed native adaptive_price_refresh@7 is never invoked.
Only after an ACCEPTED refresh, still inside the singleflight, the official publish_shop_card (v27 reads the same
price_reader) is called once through call_tool; failed/rejected refreshes never publish. call_tool must be the
toolbox's base call (market_runtime passes super().call), so publishing never re-enters this hook."""
import os
import threading
import time

import price_reader

STAMP = 'price_snapshot_attempt.stamp'
PUBLISHER = 'publish_shop_card'
_lock = threading.Lock()


def _ledger_fetch(url, params):
    import httpx
    r = httpx.get(url, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def _due(root, now, refresh_seconds):
    try:
        return now - os.stat(os.path.join(root, STAMP)).st_mtime >= refresh_seconds
    except OSError:
        return True


def _claim(root, now):
    """Atomic stamp claim across threads/processes: O_EXCL temp then replace; losers skip."""
    tmp = os.path.join(root, STAMP + '.claim')
    try:
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, 'w') as f:
        f.write(str(now))
    os.replace(tmp, os.path.join(root, STAMP))
    return True


def refresh_now(root, call_tool, own_shops=(), fetch=_ledger_fetch, now=None):
    import price_snapshot

    def inventory():
        out = call_tool('shop_inventory_read', {})
        return out.get('result', out) if isinstance(out, dict) else out
    return price_snapshot.run_stage(root, fetch, inventory, now, own_shops)


def maybe_refresh(root, call_tool, own_shops=(), fetch=_ledger_fetch, now=None, background=True, log=None):
    """Returns 'inactive' | 'fresh' | 'busy' | 'started' | proposal status (when background=False)."""
    root = str(root)
    now = time.time() if now is None else now
    mode, _ = price_reader.activation(root)
    if mode != 'active':
        return 'inactive'
    try:
        import price_snapshot
        refresh = int(price_snapshot.load_bounds(root).get('refresh_seconds', 900))
    except (OSError, ValueError):
        refresh = 900
    if not _due(root, now, refresh):
        return 'fresh'
    if not _lock.acquire(blocking=False):
        return 'busy'
    if not _claim(root, now):
        _lock.release()
        return 'busy'

    def work():
        try:
            rec = refresh_now(root, call_tool, own_shops, fetch)
            status = rec.get('status')
        except Exception as e:                       # fail closed: supersede any older accepted proposal
            status = 'error:%s' % type(e).__name__
            try:
                import price_snapshot
                price_snapshot.atomic_write(os.path.join(root, price_snapshot.PROPOSAL),
                                            {'schema': price_snapshot.PROPOSAL_SCHEMA, 'status': 'rejected',
                                             'generated_at': int(time.time()), 'reason': status, 'prices': {}})
            except Exception:
                pass
        published = None
        try:
            if status == 'accepted':
                try:
                    out = call_tool(PUBLISHER, {})
                    result = out.get('result') if isinstance(out, dict) else None
                    published = 'ok' if (isinstance(out, dict) and out.get('ok') is True
                                          and isinstance(result, dict) and result.get('ok') is True) else 'failed'
                except Exception as e:
                    published = 'error:%s' % type(e).__name__
        finally:
            _lock.release()
        if log:
            log('[price] snapshot refresh %s%s' % (status, '' if published is None else '; card publish ' + published))
        return status
    if background:
        threading.Thread(target=work, name='price-snapshot-refresh', daemon=True).start()
        return 'started'
    return work()
