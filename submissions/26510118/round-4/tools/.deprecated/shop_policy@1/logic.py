import fcntl
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

FILE = Path('data/policy.json')
FIXED = {'minimum_cash': 1000000, 'required_grade': 'A', 'retail_cap_pct': 100, 'warranty_hours': 72, 'private_sales': True, 'fee_pct': 1, 'fee_flat': 210, 'refund_risk_pct': 3, 'holding_bp_per_hour': 50, 'first_markdown_pct_of_retail': 90, 'late_markdown_hours': 40, 'late_pct_of_retail': 80, 'clear_before_hours': 48, 'review_buy_cost': 500000, 'quote_valid_seconds': 120, 'wholesale_gap_seconds': 10}
LIMITS = {'haggle_pct': (80, 70, 90), 'display_min_retail': (100000, 70000, 150000), 'inquiry_min_retail': (40000, 30000, 60000), 'stock_cost_cap': (2000000, 1000000, 3000000), 'first_markdown_hours': (24, 12, 36), 'forum_interval_minutes': (10, 5, 30)}


def initial():
    return {'schema': 1, 'fixed': dict(FIXED), 'adjustable': {**{k: v[0] for k, v in LIMITS.items()}, 'display_skus': []}, 'history': []}


def allowed(key, val):
    if key in LIMITS:
        _, low, high = LIMITS[key]
        return type(val) is int and low <= val <= high
    return key == 'display_skus' and isinstance(val, list) and all(isinstance(s, str) and re.fullmatch(r'[^\s\x00-\x1f\x7f]+', s) for s in val) and len(set(val)) == len(val)


def edit(doc, changes, reason, when):
    if not isinstance(changes, dict) or not changes:
        raise ValueError('changes_required')
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
        raise ValueError('reason_required_max_1000')
    current = doc['adjustable']
    for key, val in changes.items():
        if not allowed(key, val):
            raise ValueError('invalid_adjustment:' + key[:80])
    diff = {key: {'before': current[key], 'after': val} for key, val in changes.items() if current[key] != val}
    if not diff:
        return doc
    return {**doc, 'adjustable': {**current, **changes}, 'history': doc['history'] + [{'at': when, 'reason': reason.strip(), 'changes': diff}]}


def load():
    doc = json.loads(FILE.read_text(encoding='utf-8'))
    a = doc['adjustable']
    if doc['schema'] != 1 or json.dumps(doc['fixed'], sort_keys=True) != json.dumps(FIXED, sort_keys=True) or not isinstance(doc['history'], list) or not isinstance(a, dict) or set(a) != set(LIMITS) | {'display_skus'} or not all(allowed(k, v) for k, v in a.items()):
        raise ValueError('invalid_policy_file')
    return doc


def save(doc):
    tmp = FILE.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, FILE)


def view(doc, updated=False):
    hist = doc['history']
    return {'ok': True, 'updated': updated, 'fixed': doc['fixed'], 'adjustable': doc['adjustable'], 'history_count': len(hist), 'last_change': hist[-1] if hist else None}


def run(args, kit):
    op = args.get('op', 'get')
    if op not in ('get', 'init', 'change'):
        return {'ok': False, 'error': 'invalid_op'}
    try:
        if op == 'get':
            return view(load())
        FILE.parent.mkdir(exist_ok=True)
        with FILE.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                doc = load()
            except FileNotFoundError:
                if op != 'init':
                    raise
                doc = initial()
                save(doc)
                return view(doc, True)
            if op == 'init':
                return view(doc)
            when = datetime.now(timezone.utc).isoformat(timespec='seconds')
            new = edit(doc, args.get('changes'), args.get('reason'), when)
            if new is not doc:
                save(new)
            return view(new, new is not doc)
    except FileNotFoundError:
        return {'ok': False, 'error': 'not_initialized'}
    except BlockingIOError:
        return {'ok': False, 'error': 'policy_busy'}
    except ValueError as exc:
        msg = str(exc)
        code = msg if msg.startswith(('invalid_adjustment:', 'reason_required', 'changes_required')) else 'invalid_policy_file'
        return {'ok': False, 'error': code}
    except (OSError, TypeError, KeyError):
        return {'ok': False, 'error': 'policy_read_write_failed'}
