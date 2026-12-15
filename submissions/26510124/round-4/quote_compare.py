"""Hold one evaluated quote while a second lot of the same SKU is drawn, then pay the better.

No API, payment or evaluation lives here. The generated quote tool draws the lot, the
generated evaluator prices it and the unchanged purchase gates pay it. This module only
moves an unpaid, already evaluated quote record aside and puts it back.

Why it is believed safe: the wholesale card says a quote waits 120 s and limits a shop to one
quote per 10 s. On the 2026-11-30 ledger another shop confirmed up to ten separate purchases
within nine seconds, twenty times, so quotes requested earlier stayed payable after later
ones. That evidence covers different SKUs only. Whether a second quote for the SAME SKU keeps
the first one payable is what the first restored purchase verifies; until then held lots are
limited to trial_max_total credits, and any failure disables the feature.
"""
import hashlib
import json
import math
from pathlib import Path
import time

from purchase_repair import save
from strategy.reactive import read

MIN_FIRST_REMAINING = 85    # seconds the first quote must still have when the second is requested
MIN_RESTORE_REMAINING = 30  # seconds needed to re-evaluate and pay a restored quote


def config(root):
    cfg = read(Path(root)/'agent.json', {}).get('quote_compare', {})
    limit = cfg.get('trial_max_total_credits')
    if cfg.get('enabled') is not True or type(limit) is not int or limit <= 0: return None
    return {'trial_max_total_credits': limit}


def state(root):
    path = Path(root)/'.local/quote-compare.json'
    data = read(path, {}) if path.exists() else {}
    if not isinstance(data, dict): raise ValueError('Quote comparison state unreadable')
    data.setdefault('trials', [])
    return data


def write(root, data):
    save(Path(root)/'.local/quote-compare.json', data)


def log(root, row):
    with (Path(root)/'.local/quote-rotation.jsonl').open('a') as stream:
        stream.write(json.dumps(row, ensure_ascii=False)+'\n')


def unpaid(root, record):
    """True only when no purchase intent or signer call can belong to this quote."""
    root = Path(root); qid = record['response']['quote']
    purchases = read(root/'state/shop/purchases.json', {}) if (root/'state/shop/purchases.json').exists() else {}
    if not isinstance(purchases, dict): return False
    for row in purchases.values():
        if (not isinstance(row, dict) or row.get('status') != 'confirmed' or row.get('quote') == qid
                or row.get('quote_response', {}).get('quote') == qid): return False
    journal = root/'.local/wallet-attempts.jsonl'
    if journal.exists():
        for line in journal.read_text().splitlines():
            row = json.loads(line)
            if (row.get('tool') == 'shop_purchase' and row.get('state') == 'started'
                    and type(row.get('at')) in (int, float) and row['at'] >= record['observed_at']): return False
    return True


def alive(record, now, margin):
    ttl = record['response']['expires_in']
    return (type(ttl) in (int, float) and math.isfinite(ttl) and 0 < ttl <= 120
            and 0 <= now-record['observed_at'] and now < record['observed_at']+ttl-margin)


def estimate(root, sku, qid):
    """The evaluator's own expected profit for exactly this quote, or None."""
    item = read(Path(root)/'state/shop/evidence.json', {}).get('catalog', {}).get(sku, {})
    basis = item.get('estimate_basis') or {}
    net = item.get('expected_net_profit_credits')
    return net if basis.get('quote') == qid and type(net) is int and net > 0 else None


def want_second(root, quote, timing, pacing_wait, now):
    """Called where the flow would otherwise pay an evaluated quote. Returns True to draw again."""
    root = Path(root); cfg = config(root)
    if not cfg: return False
    data = state(root)
    if data.get('disabled'): return False
    qid = quote['response']['quote']; active = data.get('active')
    if data.get('settled_quote') == qid: return False   # Already the winner of a comparison.
    if active and active.get('quote') != qid and active.get('stage') != 'second_requested':
        # The quote this state was about is gone (expired or refused before any payment).
        if active.get('stage') == 'restored':
            data['trials'] = (data['trials']+[{'at': now, 'sku': active['sku'], 'first': active['quote'],
                'first_net': active['net'], 'verdict': active.get('verdict'), 'paid': None}])[-50:]
        active = None; data.pop('active'); write(root, data)
    if active and active.get('stage') != 'want_second': return False
    net = estimate(root, quote['sku'], qid)
    total = quote['response'].get('total')
    ok = (net is not None and type(total) is int
          and (data.get('verified') is True or total <= cfg['trial_max_total_credits'])
          and quote.get('remaining_seconds', 0)-pacing_wait >= MIN_FIRST_REMAINING
          and timing.get('open') is True and timing.get('seconds_until_close', 0)-pacing_wait >= 15)
    if not ok:
        if active: data.pop('active', None); write(root, data)
        return False
    if not active:
        data['active'] = {'stage': 'want_second', 'quote': qid, 'sku': quote['sku'], 'net': net, 'at': now}
        write(root, data)
    return True


def prepare_hold(root, context, sku, now):
    """Under the execution lock, immediately before the generated quote tool runs.

    None: this is not a comparison draw, ordinary rules apply. '': first quote set aside.
    Any other string: refuse the quote request and keep the current quote.
    """
    root = Path(root)
    if not config(root): return None
    data = state(root); active = data.get('active')
    current = context.get('purchase_handoff', {}).get('quote')
    if (not active or active.get('stage') != 'want_second' or not current
            or current['response']['quote'] != active['quote'] or sku != active['sku'] or current['sku'] != sku):
        return None
    path = root/'state/shop/supply_quote.json'; saved = read(path)
    try:
        if (saved['status'] != 'quoted' or saved['http_status'] != 402 or saved['sku'] != sku
                or saved['response'] != current['response'] or saved['observed_at'] != current['observed_at']
                or current.get('evaluation_quote') != active['quote']
                or estimate(root, sku, active['quote']) != active['net']
                or not alive(saved, now, MIN_FIRST_REMAINING-5) or not unpaid(root, saved)):
            return 'First quote is not a fresh evaluated unpaid quote; pay or keep it instead of drawing again'
    except (KeyError, TypeError, ValueError, OSError):
        return 'First quote unreadable; preserve it'
    active.update(stage='second_requested', held=saved, held_at=now)
    write(root, data)                               # Persist the held record before touching the file.
    save(path, dict(saved, status='held_for_comparison', held_at=now))
    log(root, {'at': now, 'quote': active['quote'], 'sku': sku, 'status': 'held_for_comparison', 'net': active['net']})
    return ''


def review(root, context, now):
    """Decide what happens to a held first quote. Returns a wait step after changing files, else None."""
    root = Path(root)
    path = root/'.local/quote-compare.json'
    if not path.exists(): return None
    data = state(root); active = data.get('active')
    if not active or 'held' not in active or active.get('stage') != 'second_requested': return None
    held = active['held']; sku = active['sku']
    saved = read(root/'state/shop/supply_quote.json', {})
    if not isinstance(saved, dict) or saved.get('status') in ('requesting', 'uncertain'):
        return None                                 # An unresolved request is never overwritten.
    second = context.get('purchase_handoff', {}).get('quote')
    second_id = second['response']['quote'] if second else None
    verdict = None
    if second and second_id != active['quote']:
        net = estimate(root, sku, second_id)
        profit = context.get('purchase_profit_check', {})
        rejected = (profit.get('quote') == second_id and profit.get('status') == 'rejected')
        try:
            from strategy.purchase_quality import check
            rejected = rejected or check(context['purchase_handoff'], now)['status'] == 'rejected'
        except (KeyError, TypeError, ValueError): pass
        evaluation = read(root/'.local/shop-flow.json', {}).get('evaluation', {})
        if evaluation.get('quote') == second_id and evaluation.get('result', {}).get('status') == 'rejected':
            rejected = True
        if rejected: verdict = 'second_rejected'
        elif second.get('evaluation_quote') != second_id or net is None:
            # Still being evaluated. Give up the first only when it can no longer be paid.
            if alive(held, now, MIN_RESTORE_REMAINING): return None
            verdict = 'first_expired'
        else:
            verdict = 'second_better' if net > active['net'] else 'first_better'
            active['second_net'] = net
    elif not second:
        verdict = 'second_unavailable'
    else:
        return None                                 # The saved quote is already the held one.
    restore = verdict in ('second_rejected', 'first_better', 'second_unavailable')
    if restore and not alive(held, now, MIN_RESTORE_REMAINING):
        restore = False; verdict += '_first_expired'
    if restore and saved.get('status') == 'quoted' and not unpaid(root, saved):
        return None                                 # A payment for the second quote may be in flight.
    trial = {'at': now, 'sku': sku, 'first': active['quote'], 'first_net': active['net'],
             'second': second_id, 'second_net': active.get('second_net'), 'verdict': verdict}
    if restore:
        if saved.get('status') == 'quoted' and saved.get('response', {}).get('quote'):
            folder = root/'.local/rejected-quotes'; folder.mkdir(parents=True, exist_ok=True)
            archive = folder/(hashlib.sha256(saved['response']['quote'].encode()).hexdigest()+'.json')
            if not archive.exists():
                with archive.open('x') as stream:
                    json.dump({'quote': saved, 'evaluation': {'quote': saved['response']['quote'], 'at': now,
                        'source': 'quote_compare', 'result': {'status': 'rejected', 'reason': verdict}}},
                        stream, ensure_ascii=False)
        save(root/'state/shop/supply_quote.json', held)
        active['stage'] = 'restored'; active['verdict'] = verdict
        write(root, data)
        log(root, dict(trial, quote=active['quote'], status='restored_held'))
        return {'wait': 1, 'reason': 'Comparison: first lot restored ('+verdict+'); re-evaluate then pay it'}
    data['trials'] = (data['trials']+[trial])[-50:]
    if second_id: data['settled_quote'] = second_id   # Pay or drop this one; never chain comparisons.
    data.pop('active')
    write(root, data)
    log(root, dict(trial, quote=active['quote'], status='released_held'))
    return {'wait': 1, 'reason': 'Comparison: first lot released ('+verdict+')'}


def purchase_result(root, result):
    """Record whether a restored (older) quote was still payable after a newer one."""
    root = Path(root)
    if not (root/'.local/quote-compare.json').exists(): return
    data = state(root); active = data.get('active')
    if not active or active.get('stage') != 'restored' or not isinstance(result, dict): return
    qid = result.get('quote')
    status = result.get('status')
    if qid is None and status in ('rejected',): return   # No payment was attempted; the flow may retry.
    if qid is not None and qid != active['quote']: return
    confirmed = status == 'confirmed' and qid == active['quote']
    trial = {'at': time.time(), 'sku': active['sku'], 'first': active['quote'], 'first_net': active['net'],
             'second_net': active.get('second_net'), 'verdict': active.get('verdict'),
             'paid': 'first', 'purchase_status': status}
    data['trials'] = (data['trials']+[trial])[-50:]
    if confirmed: data['verified'] = True
    else: data['disabled'] = {'at': trial['at'], 'reason': 'restored quote purchase was not confirmed', 'status': status}
    data.pop('active')
    write(root, data)
    log(root, dict(trial, quote=active['quote'], status='held_purchase_confirmed' if confirmed else 'held_purchase_failed'))
