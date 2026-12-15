"""Ask the market again to confirm a purchase that was paid on chain but never confirmed.

2026-12-11 10:20: a 120 s quote was paid 128 s after it was drawn. The transfer landed (nonce 176) but
POST /api/supply did not answer 2xx, the record stayed 'paid_unconfirmed', every observation failed with
'unresolved purchase', and the inventory role only slept. The purchase tool can retry the confirmation
without a transfer, but the entry gates in front of it need a live quote, so nothing ever called it again.

This module repeats exactly that confirmation request. It never sends money and never changes a record
unless the market returns the very unit and total that were quoted. Every answer is written to
logs/purchase-confirm.jsonl, because the tool kept none and the first failure could not be explained.
"""
import json
import math
import os
import re
import time
from pathlib import Path

import httpx

LOG = 'logs/purchase-confirm.jsonl'
PACE = '.local/purchase-confirm.json'
TX = re.compile(r'0x[0-9a-fA-F]{64}')


def _read(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def _save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    os.replace(tmp, path)


def pending(purchases):
    """The single paid-but-unconfirmed record, or None. Anything else is left for a person."""
    if not isinstance(purchases, dict):
        return None
    open_rows = [r for r in purchases.values() if not isinstance(r, dict) or r.get('status') != 'confirmed']
    if len(open_rows) != 1 or not isinstance(open_rows[0], dict):
        return None
    row = open_rows[0]
    quoted = (row.get('quote_response') or {}).get('units') if isinstance(row.get('quote_response'), dict) else None
    if (row.get('status') != 'paid_unconfirmed' or not isinstance(row.get('tx_hash'), str)
            or not TX.fullmatch(row['tx_hash']) or not isinstance(row.get('quote'), str) or not row['quote']
            or type(row.get('qty')) is not int or row['qty'] < 1 or not isinstance(row.get('sku'), str)
            or not isinstance(quoted, list) or len(quoted) != row['qty']
            or purchases.get(row.get('request_id')) is not row):
        return None
    return row


def matches(row, result):
    """Same rule as the purchase tool: the quoted units and total, nothing else."""
    try:
        units = result['units']
        quoted = row['quote_response']['units']
        if not isinstance(units, list) or len(units) != row['qty']:
            return False
        for got, want in zip(units, quoted):
            if (not isinstance(got, dict) or got.get('sku') != row['sku'] or not want.get('unit')
                    or got.get('unit') != want.get('unit')):
                return False
        return result.get('total') == row['quote_response']['total']
    except (KeyError, TypeError, AttributeError):
        return False


def retry(root, market, token, now=None, post=httpx.post):
    """One paced confirmation request. Returns None when nothing is pending, else {'wait', 'reason', 'status'}."""
    root = Path(root)
    now = time.time() if now is None else now
    path = root / 'state/shop/purchases.json'
    purchases = _read(path, None)
    row = pending(purchases)
    if row is None:
        return None
    pace = _read(root / PACE, {})
    until = pace.get('not_before', 0) if isinstance(pace, dict) and pace.get('request_id') == row['request_id'] else 0
    if type(until) in (int, float) and math.isfinite(until) and now < until:
        return {'status': 'paced', 'wait': min(60, max(1, math.ceil(until - now))),
                'reason': '결제된 매입의 확정 재요청 대기 (송금 없음)'}
    entry = {'at': now, 'request_id': row['request_id'], 'quote': row['quote'], 'tx_hash': row['tx_hash']}
    delay, status = 60, 'failed'
    try:
        response = post(market.rstrip('/') + '/api/supply', headers={'Authorization': 'Bearer ' + token},
                        json={'quote': row['quote'], 'tx_hash': row['tx_hash']}, timeout=20)
        entry['http_status'] = response.status_code
        entry['body'] = response.text[:800]
        if 200 <= response.status_code < 300:
            result = response.json()
            if matches(row, result):
                row['result'] = result
                row['status'] = 'confirmed'
                _save(path, purchases)
                delay, status = 5, 'confirmed'
            else:
                delay, status = 300, 'mismatch'
        elif response.status_code == 429:
            try:
                wait = response.json().get('wait')
            except (ValueError, AttributeError):
                wait = None
            delay = math.ceil(wait) + 1 if type(wait) in (int, float) and math.isfinite(wait) and 0 <= wait <= 1500 else 30
            status = 'rate_limited'
        elif 400 <= response.status_code < 500 and response.status_code != 408:
            delay, status = 300, 'refused'   # The market said no; a person decides what the payment was.
    except (httpx.HTTPError, ValueError, OSError) as error:
        entry['error'] = type(error).__name__
    entry['status'] = status
    try:
        log = root / LOG
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open('a') as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + '\n')
        _save(root / PACE, {'request_id': row['request_id'], 'not_before': now + delay, 'last': status})
    except OSError:
        pass
    reason = {'confirmed': '결제된 매입이 시장에서 확정됨; 관측 갱신 대기',
              'refused': '시장이 결제된 매입의 확정을 거절함; 사람 확인 필요',
              'mismatch': '시장 응답이 견적과 달라 확정하지 않음; 사람 확인 필요'}.get(
                  status, '결제된 매입의 확정 재요청 실패; 다시 시도 예정 (송금 없음)')
    return {'status': status, 'wait': min(60, delay), 'reason': reason}
